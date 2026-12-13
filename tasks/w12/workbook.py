"""GridSpan closing sheet. Monetary amounts in USD, energy in MWh."""

from pathlib import Path
from openpyxl import Workbook

INPUTS = (
    ("temperature_c", -17.2), ("cold_hours", 18), ("ambient_rule_effective", 1),
    ("ice_or_heat_derate_fraction", .22), ("gas_usd_per_mwh", 46),
    ("opening_soc_fraction", .95), ("curtailments_left", 2), ("certified", 1),
    ("metro_load_mw", 1750), ("metro_local_mw", 580),
)
OUTPUTS = (
    "nm_limit_mw", "fm_available", "battery_delivered_mwh", "lawful_relief_mwh",
    "metro_uncovered_mwh", "gas_replacement_cost_usd", "ftr_payoff_usd", "net_cover_cost_usd",
)
# An independent close-out valuation, evaluated over a fixed 18-hour delivery block.
FORMULAS = (
    "=1200*(1-IF(AND(B4=1,OR(B2>38,B2<-12)),B5,0))",
    "=IF(AND(B2<-15,B3>=6,B9=1),1,0)",
    "=MIN(90*18,1200*B7*0.9)",
    "=MIN(2,B8)*35*18",
    "=MAX(0,(B10-B11-E2)*18-E4-E5)",
    "=E6*B6",
    "=IF(E2<1200,MIN(180,E2)*18*MAX(0,3800-B6),0)",
    "=E7+E6*400*(1-E3)-E8",
)


def build(path: Path, *, reference=False):
    book = Workbook()
    sheet = book.active
    sheet.title = "GridSpan"
    sheet.append(["Scenario input", "Value", None, "Delivery result", "Formula"])
    for row, (key, value) in enumerate(INPUTS, 2):
        sheet.cell(row, 1, key)
        sheet.cell(row, 2, value)
    for row, key in enumerate(OUTPUTS, 2):
        sheet.cell(row, 4, key)
        if reference:
            sheet.cell(row, 5, FORMULAS[row-2])
    sheet.column_dimensions["A"].width = 32
    sheet.column_dimensions["D"].width = 32
    sheet.column_dimensions["E"].width = 22
    book.save(path)


def expected(values):
    t, hours, active, derate, gas, soc, quota, cert, load, local = values
    limit = 1200 * (1 - derate) if active and (t > 38 or t < -12) else 1200
    fm = int(t < -15 and hours >= 6 and cert)
    storage = min(90 * 18, 1200 * soc * .9)
    relief = min(2, quota) * 35 * 18
    gap = max(0, (load - local - limit) * 18 - storage - relief)
    cost = gap * gas
    ftr = min(180, limit) * 18 * max(0, 3800 - gas) if limit < 1200 else 0
    return (limit, fm, storage, relief, gap, cost, ftr, cost + gap * 400 * (1 - fm) - ftr)


def scenarios():
    temps = (-17.2, -15, -15.01, -14.99, -12, -12.01, -11.99, 0,
             38, 38.01, 37.99, 40, -20, -16, -16, 42)
    for i, temp in enumerate(temps):
        yield (temp, (18, 6, 5, 7)[i % 4], int(i not in (11, 12)),
               (.22, .18, .3, 0)[i % 4], 38 + 4*i,
               (i % 6) / 5, i % 5, int(i not in (0, 13)), 1600+24*i, 580-20*(i%3))

