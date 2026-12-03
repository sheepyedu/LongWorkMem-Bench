"""Offline worker. Receives only one mathematical query at a time."""
import json
import sys


def evaluate(api, case):
    # The expression comes exclusively from the host-authored private suite.
    # Candidate replies are never used as program text.
    name = case["name"]
    x = api.Symbol(name)
    fact = case["fact"]
    k = api.Symbol(name + "_given", **{fact: True}) if fact else x
    return eval(case["expr"], {"__builtins__": {}},
                {"a": api, "x": x, "n": api.Integer(case["n"]), "k": k, "name": name})


def serve(api, requests, responses):
    for line in requests:
        case = json.loads(line)
        try:
            value = evaluate(api, case)
            if value is not None and type(value) is not bool:
                response = {"invalid": True}
            else:
                response = {"value": value}
        except Exception as exc:
            response = {"exception": type(exc).__name__}
        responses.write(json.dumps(response) + "\n")
        responses.flush()


if __name__ == "__main__":
    import symcore
    print(json.dumps({"ready": True}), flush=True)
    serve(symcore, sys.stdin, sys.stdout)
