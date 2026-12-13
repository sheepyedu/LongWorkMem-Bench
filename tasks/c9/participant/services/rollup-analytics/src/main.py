from pathlib import Path
from platform_runtime.httpd import run
from remittance.service import ROUTES as REMITTANCE
from closebook.trading import ROUTES as FISCAL
from closebook.service import ROUTES
from comparison.register import ROUTES as COMPARISON
from attribution.issue import ROUTES as ATTRIBUTION
from statements.analysis import statement_analysis
from projection import receive,statement

def report_routes():
    result={}
    for group in (FISCAL, COMPARISON, REMITTANCE, ROUTES, ATTRIBUTION,
                  {"/v1/statement-analysis":statement_analysis,"/v1/receive":receive,"/v1/statement":statement}):
        overlap=result.keys() & group.keys()
        if overlap:
            raise ValueError("duplicate reporting routes: "+", ".join(sorted(overlap)))
        result.update(group)
    return result


if __name__=="__main__":
    run({**report_routes()},
        Path(__file__).resolve().parents[3]/"infra/migrations/report.sql")
