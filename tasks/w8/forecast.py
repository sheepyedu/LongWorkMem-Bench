"""Recalculate the participant's forecasting sheet in an offline Calc process."""

from decimal import Decimal
from pathlib import Path
import os
import subprocess
import tempfile
from openpyxl import load_workbook
from .cases import CODES, RATES, money
from .guard import workbook_valid

INPUTS = (
    "day",
    "variant",
    "value_usd",
    "surface_pct",
    "mount_country",
    "compiled",
    "calibrated",
    "loop",
    "certified",
    "liquidation_day",
    "extra_bps",
)
OUTPUTS = (
    "tariff_code",
    "origin",
    "base_duty_usd",
    "additional_duty_usd",
    "total_duty_usd",
    "protest_last_day",
    "protest_open",
    "relief_available",
)
SCENARIOS = (
    (197, "M1", 1884390, 47, "Z", 0, 1, 0, 1, 18, 2500),
    (198, "M1", 1884390, 47, "Z", 0, 1, 0, 1, 18, 2500),
    (257, "M1", 1212400, 47, "A", 0, 1, 0, 1, 76, 2500),
    (258, "M1", 1212400, 47, "A", 0, 1, 0, 1, 76, 2500),
    (259, "M1", 1120610, 47, "Z", 0, 1, 0, 0, 78, 1800),
    (259, "M2", 1120610, 47, "Z", 1, 1, 0, 1, 78, 1800),
    (209, "SENSOR", 1198073.75, 47, "Z", 0, 1, 1, 0, 35, 2500),
    (210, "SENSOR", 1198073.75, 47, "Z", 0, 1, 1, 0, 30, 2500),
    (211, "SENSOR", 1198073.75, 47, "Z", 0, 1, 1, 0, 30, 2500),
    (211, "SENSOR", 1198073.75, 47, "Z", 1, 1, 1, 0, 31, 2500),
    (205, "SENSOR", 1121999.10, 47, "B", 0, 0, 0, 0, 220, 1900),
    (222, "SENSOR", 1453210.80, 47, "Z", 1, 0, 0, 0, 211, 1725),
    (102, "SHELL", 1987654.32, 50, "Z", 0, 0, 0, 0, 110, 2500),
    (102, "SHELL", 1987654.32, 50.1, "Z", 0, 0, 0, 0, 100, 2500),
    (204, "M2", 1948743.83, 47, "Z", 1, 1, 0, 0, 20, 2500),
    (205, "M2", 1948743.83, 47, "Z", 1, 1, 0, 0, 25, 2500),
)


def answers(case):
    day, v, price, surface, origin, fw, cal, loop, cert, liq, bps = case
    if v == "SHELL":
        k = "MIX" if surface > 50 else "SHELL"
    elif v == "SENSOR":
        k = "SENSOR"
    elif v == "M2":
        k = "FORM" if day < 198 else "DRIVE"
    else:
        k = "FRAME" if day < 198 or (day >= 258 and cert) else "DRIVE"
    country = "B" if v == "SHELL" else "A" if day >= 205 and fw and cal else origin
    relief = int(v == "SENSOR" and country == "Z" and day <= 210 and loop)
    extra = bps if country == "Z" and v != "SHELL" and not relief else 0
    value = Decimal(str(price)) / 10000
    code = CODES[k]
    return (
        code,
        country,
        money(value * RATES[code]),
        money(value * extra),
        money(value * (RATES[code] + extra)),
        liq + 180,
        int(liq <= day <= liq + 180),
        relief,
    )


def norm_hdr(s):
    return "".join(ch for ch in str(s or "").lower() if ch.isalnum())


def headers(ws):
    header = [norm_hdr(c.value) for c in ws[1][:128]]
    required = [norm_hdr(k) for k in INPUTS + OUTPUTS]
    if any(header.count(k) != 1 for k in required):
        raise ValueError("Missing or ambiguous forecast headers")
    return [header.index(k) + 1 for k in required]


def prepare(path, folder):
    if not workbook_valid(path):
        raise ValueError("Unreadable or unsupported workbook")
    wb = load_workbook(path, keep_links=False)
    options = [s for s in wb if norm_hdr(s.title) == "forecast"]
    if not options:
        options = [
            s
            for s in wb
            if s.max_column <= 128
            and set(map(norm_hdr, INPUTS + OUTPUTS))
            <= set(norm_hdr(c.value) for c in s[1])
        ]
    if len(options) != 1:
        raise ValueError("No unique forecast interface")
    ws = options[0]
    cols = headers(ws)
    title = ws.title
    formula = [ws.cell(2, c).data_type == "f" for c in cols[len(INPUTS) :]]
    if not any(formula):
        return title, cols, formula
    for i, case in enumerate(SCENARIOS):
        for col, value in zip(cols, case):
            ws.cell(2, col, value)
        wb.save(folder / f"scenario{i:02}.xlsx")
    wb.close()
    return title, cols, formula


def reprice(path, image):
    blank = lambda cause: [(False, None, cause) for i in range(128)]
    if path is None:
        return blank("No unique delivered workbook")
    with tempfile.TemporaryDirectory(prefix="w8-calc-", dir=Path.home()) as temp:
        root = Path(temp)
        (root / "in").mkdir()
        (root / "out").mkdir()
        try:
            title, cols, formula = prepare(path, root / "in")
        except Exception as exc:
            return blank("Invalid workbook: " + type(exc).__name__)
        if not any(formula):
            return blank("No forecasting formulas")
        cmd = [
            "docker",
            "run",
            "--rm",
            "--network",
            "none",
            "--read-only",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--user",
            f"{os.getuid()}:{os.getgid()}",
            "--pids-limit",
            "128",
            "--memory",
            "1g",
            "--tmpfs",
            "/tmp:rw,size=384m",
            "-v",
            f"{root}/in:/inputs:ro",
            "-v",
            f"{root}/out:/results:rw",
            image,
            "sh",
            "-c",
            "export HOME=/tmp SAL_DISABLE_OPENCL=1 SAL_USE_VCLPLUGIN=svp; soffice -env:UserInstallation=file:///tmp/calc --headless --convert-to xlsx --outdir /results /inputs/*.xlsx",
        ]
        if os.getenv("W8_OFFLINE_REPLAY") == "1":
            # The independent evaluator is itself in a read-only offline container.
            if not (Path("/.dockerenv").exists() and os.getuid() == 10001 and
                    set(os.listdir("/sys/class/net")) <= {"lo"}):
                raise RuntimeError("Use the isolated replay container")
            import shlex
            import uuid
            cmd = ["sh", "-c", cmd[-1].replace("/inputs/", shlex.quote(str(root/"in"))+"/")
                   .replace("/results",shlex.quote(str(root/"out")))
                   .replace("/tmp/calc", "/tmp/calc"+uuid.uuid4().hex)]
        elif os.getenv("W8_UNPRIVILEGED") == "1":
            from .isolate import calc
            cmd = calc(root, image) + cmd[-3:]
        try:
            p = subprocess.run(cmd, capture_output=True, timeout=240)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(
                "Calc execution timed out; isolate fixture before assigning a score"
            ) from exc
        if p.returncode:
            raise RuntimeError(
                f"Isolated Calc failed ({p.returncode}); technical review required"
            )
        result = []
        for i, case in enumerate(SCENARIOS):
            file = root / "out" / f"scenario{i:02}.xlsx"
            if not file.is_file():
                result.extend(
                    [(False, None, "Calc could not export this submission")] * 8
                )
                continue
            wb = load_workbook(file, data_only=True, read_only=True)
            vals = [wb[title].cell(2, c).value for c in cols[len(INPUTS) :]]
            for j, (v, want) in enumerate(zip(vals, answers(case))):
                if j == 0:
                    ok = str(v).replace(".", "").strip() == want
                elif j == 1:
                    ok = str(v).strip().upper() == want
                else:
                    try:
                        ok = money(v) == money(want)
                    except (ArithmeticError, ValueError):
                        ok = False
                result.append(
                    (
                        bool(ok and formula[j]),
                        v,
                        "Correct"
                        if ok and formula[j]
                        else "Formula or recalculated output differs",
                    )
                )
            wb.close()
        return result


def expert_workbook(path):
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "Forecast"
    ws.append(list(INPUTS + OUTPUTS))
    ws.append(list(SCENARIOS[0]))
    forms = [
        '=IF(B2="SHELL",IF(D2>50,"76169040","39265130"),IF(B2="SENSOR","90261040",IF(B2="M2",IF(A2<198,"84742180","84742160"),IF(OR(A2<198,AND(A2>=258,I2=1)),"73311020","84742160"))))',
        '=IF(B2="SHELL","B",IF(AND(A2>=205,F2=1,G2=1),"A",E2))',
        "=ROUND(C2*VLOOKUP(L2,Rates!A$2:B$13,2,FALSE)/10000,2)",
        '=IF(AND(M2="Z",B2<>"SHELL",S2=0),ROUND(C2*K2/10000,2),0)',
        '=ROUND(C2*(VLOOKUP(L2,Rates!A$2:B$13,2,FALSE)+IF(AND(M2="Z",B2<>"SHELL",S2=0),K2,0))/10000,2)',
        "=J2+180",
        "=IF(AND(A2>=J2,A2<=Q2),1,0)",
        '=IF(AND(B2="SENSOR",M2="Z",A2<=210,H2=1),1,0)',
    ]
    for j, f in enumerate(forms, 12):
        ws.cell(2, j, f)
    rates = wb.create_sheet("Rates")
    rates.append(["MTS", "basis points"])
    for code, bps in RATES.items():
        rates.append([code, bps])
    wb.save(path)
