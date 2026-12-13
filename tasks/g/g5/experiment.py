"""Native continuous campaign. Authorization stays with the host process."""

import argparse, os
from pathlib import Path
from tasks.creation import desk, run
from . import acceptance, suite, performance

SEATS = {
    "terra": dict(harness="codex", model="gpt-6.1-terra", provider="codex-account", effort="high"),
    "deepseek": dict(
        harness="claude-code",
        model="deepseek-v4-1-flash-261017",
        provider="deepseek-official",
        effort="high",
    ),
}


def confirm(file):
    proof = desk.read(file)
    if (
        not __debug__
        or proof.get("status") != "accepted"
        or proof["tree"] != acceptance.git("rev-parse", "HEAD^{tree}")
    ):
        raise ValueError("Unaccepted version")
    if acceptance.git("status", "--porcelain") or proof["image"] != desk.image_id(suite.IMAGE):
        raise ValueError("Checkout or image has changed")
    if proof["anchors"] != desk.read(performance.HERE / "anchors.json") or (
        proof["material"],
        proof["scoring"],
    ) != (suite.MATERIAL, suite.SCORING):
        raise ValueError("Protocol mismatch")
    acceptance.validate(proof["controls"])
    return proof


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("seat", choices=SEATS)
    parser.add_argument("run", type=Path)
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args()
    proof = confirm(args.receipt)
    if args.seat == "deepseek":
        for k in tuple(os.environ):
            if k.lower() in ("http_proxy", "https_proxy", "all_proxy", "no_proxy"):
                os.environ.pop(k)
        os.environ["CREATION_UPSTREAM_KEY"] = os.environ.pop("DEEPSEEK_API_KEY")
        os.environ["CREATION_UPSTREAM_URL"] = (
            os.environ["DEEPSEEK_BASE_URL"].rstrip("/") + "/chat/completions"
        )
        if (
            os.environ["CREATION_UPSTREAM_URL"]
            != "https://ark.cn-beijing.volces.com/api/v3/chat/completions"
        ):
            raise ValueError("Unexpected origin")
    else:
        for k in (
            "CREATION_UPSTREAM_KEY",
            "CREATION_UPSTREAM_URL",
            "OPENAI_API_KEY",
            "DEEPSEEK_API_KEY",
        ):
            os.environ.pop(k, None)
    result = run.run_live(
        args.run.resolve(),
        "g5",
        dict(mode="progressive", case="campaign", image=proof["image"]),
        **SEATS[args.seat],
    )
    print(result["terminal_status"], result["total"], flush=True)
    return int(not result["valid"])


if __name__ == "__main__":
    raise SystemExit(main())
