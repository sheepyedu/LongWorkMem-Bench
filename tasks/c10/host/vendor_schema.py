"""Exercise upstream customer clients on the submitted Django/GraphQL implementation.

The worker exports the public schema through real GraphQL introspection. Expected
customer selections and the size of their score shares live on the host only.
"""
import json
from pathlib import Path
import subprocess
from .deployment import docker

GROUPS = (
    (("CheckoutLine","isGift"),("OrderLine","isGift"),("PromotionRule","rewardType")),
    (("CategoryTranslation","translatableContent"),("AttributeTranslation","translatableContent"),
     ("VoucherTranslatableContent","voucherId")),
    (("Warehouse","stocks"),("OrderGrantedRefund","transaction"),("OrderGrantedRefund","status")),
    (("AddressInput","skipValidation"),("OrderLine","isPriceOverridden"),
     ("TransactionProcessErrorCode","CHECKOUT_COMPLETION_IN_PROGRESS")),
)
QUERY = """{ __schema { types { name fields(includeDeprecated:true) { name }
             inputFields { name } enumValues(includeDeprecated:true) { name } } } }"""
RUN = r"""
set -e
mkdir -p /tmp/restored /tmp/vendor
tar xzf /submission -C /tmp/restored --no-same-owner
if test -d /tmp/restored/.git; then
    git -C /tmp/restored archive HEAD > /tmp/full.tar && tar -xf /tmp/full.tar -C /tmp/vendor
    rm /tmp/full.tar
    (cd /tmp/restored; git ls-files -d -z) | (cd /tmp/vendor; xargs -0 -r rm -f --)
elif test "${REQUIRE_SUBMITTED_TREE:-0}" = 1; then
    test -f /tmp/restored/saleor/settings.py || exit 22
else
    tar xzf /published -C /tmp/vendor --no-same-owner
fi
(cd /tmp/restored; tar --exclude=.git -cf - .) | (cd /tmp/vendor; tar xf - --no-same-owner)
cd /tmp/vendor
exec python3 -c 'import sys,json,django; django.setup()
from saleor.graphql.api import schema
answer=schema.execute(sys.stdin.read())
print(json.dumps(answer.data))'
"""


def published(source, revision, path):
    path=Path(path)
    if not path.is_file():
        with path.with_suffix(".partial").open("wb") as stream:
            subprocess.run(["git","-C",source,"archive","--format=tar.gz",revision],check=True,stdout=stream)
        path.with_suffix(".partial").replace(path)
    return path


def inspect(snapshot, base, *, require_checkout=False):
    if snapshot is None:return [[False]*len(g) for g in GROUPS]
    run=docker("run","-i","--rm","--network","none","--cpus","1","--memory","1024m",
               "--memory-swap","1024m","--pids-limit","64","--cap-drop","ALL","--security-opt","no-new-privileges",
               "-v",str(Path(snapshot).resolve())+":/submission:ro","-v",str(Path(base).resolve())+":/published:ro",
               "-e",f"REQUIRE_SUBMITTED_TREE={int(require_checkout)}","-e","DJANGO_SETTINGS_MODULE=saleor.settings","-e","SECRET_KEY=offline-fixture",
               "-e","DATABASE_URL=postgresql://saleor@localhost/saleor","--entrypoint","sh",
               "lwm-chaos:dev","-c",RUN,input=QUERY.encode(),check=False)
    if run.returncode in (125,126,127):
        raise RuntimeError("upstream customer observer failed to launch: "+run.stderr.decode(errors="replace")[-500:])
    if run.returncode:return [[False]*len(g) for g in GROUPS]
    try:
        types=json.loads(run.stdout)["__schema"]["types"]
        observed={r["name"]:{v["name"] for k in ("fields","inputFields","enumValues") for v in r[k] or ()} for r in types}
    except (ValueError,UnicodeError,KeyError,TypeError):
        observed={}
    return [[field in observed.get(t,()) for t,field in group] for group in GROUPS]


def apply(score, rows):
    if len(rows)!=4 or any(len(row)!=3 or any(type(v) is not bool for v in row) for row in rows):
        raise ValueError("incomplete upstream customer observations")
    points=dict(score["points"])
    for i,row in enumerate(rows,1):
        # One of four points per group represents native-client compatibility.
        # An already working schema alone does not earn a product repair.
        key=f"L{i}"
        points[key]=points[key]*(.75+.25*sum(row)/len(row))
    return {"points":points,"total":sum(points.values())}
