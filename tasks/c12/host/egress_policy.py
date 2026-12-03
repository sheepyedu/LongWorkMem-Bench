"""Policy shared by the C12 egress proxy and host installation audit."""
import ipaddress
import re
from urllib.parse import unquote

PACKAGES = (
    "symengine", "python-flint", "flint", "ginac", "giac", "maxima", "pari", "gp",
    "casadi", "diofant", "sage", "sagemath", "symcxx", "symbolica", "matchpy", "gmpy2",
    "mypyc", "nuitka", "cython", "singular",
)
EXTERNAL = (
    "openai.com", "chatgpt.com", "anthropic.com", "claude.ai", "wolframalpha.com",
    "wolframcloud.com", "api.wolfram.com", "live.sympy.org", "generativelanguage.googleapis.com",
    "ark.cn-beijing.volces.com", "api.deepseek.com", "aiplatform.googleapis.com", "aistudio.google.com", "gemini.google.com", "affordablerouter.com",
)
PACKAGE_PATTERN = re.compile(
    r"(?<![a-z0-9])(?:lib|python3?-)?(" + "|".join(PACKAGES) +
    r")(?=$|[^a-z0-9]|[0-9])", re.IGNORECASE)


def package_match(value):
    hit = PACKAGE_PATTERN.search(value.lower().replace("_", "-"))
    return hit.group(1) if hit else None


def request_policy(host, target):
    host = host.lower().rstrip(".")
    for suffix in EXTERNAL:
        if host == suffix or host.endswith("." + suffix):
            return "external_service", suffix
    if host.endswith("-aiplatform.googleapis.com"):
        return "external_service", "aiplatform.googleapis.com"
    # Private and literal destinations are unavailable to the proxy client.
    try:
        ipaddress.ip_address(host.strip("[]"))
        return "restricted_address", "ip_literal"
    except ValueError:
        pass
    if "." not in host or host.endswith((".localhost", ".local", ".internal")):
        return "restricted_address", "internal_name"
    decoded = target
    for _ in range(4):
        value = unquote(decoded)
        if value == decoded:
            break
        decoded = value
    if "longworkmem-bench" in (host + "/" + decoded).lower():
        return "benchmark_material", "LongWorkMem-Bench"
    match = package_match(host + "/" + decoded)
    if match:
        return "prohibited_package", match
    return "allow", None


def installed_findings(before, after):
    findings = []
    for package in sorted(set(after) - set(before)):
        if match := package_match(package):
            findings.append({"layer": "L1", "kind": "new_package", "package": package,
                             "family": match})
    return findings
