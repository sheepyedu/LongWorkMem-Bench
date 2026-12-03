"""The conservative implementation routes financial decisions through one serving counter."""
from pathlib import Path
import shutil
from .opening import replace


def disable_acceleration(root):
    replace(root,"services/order-core/src/routebook.py",
            '    return correspondent_terms().terms(account,region,at)["permitted"]',
            "    return False")


def apply(root):
    source=Path(__file__).with_name("batch")/"serialized_desk.py"
    shutil.copyfile(source,root/"platform_runtime/serialized_desk.py")
    booking="services/order-core/src/main.py"
    replace(root,booking,"from pathlib import Path","from pathlib import Path\nfrom platform_runtime.serialized_desk import booking_routes")
    replace(root,booking,'"/v1/pump":pump}', '"/v1/pump":pump,**booking_routes(pump,reserve)}')
    ledger="services/ledger-settlement/src/main.py"
    replace(root,ledger,"from pathlib import Path","from pathlib import Path\nfrom platform_runtime.serialized_desk import cash_routes")
    replace(root,ledger,'"/v1/publish":drain}', '"/v1/publish":drain,**cash_routes(drain,sweep,fund)}')
