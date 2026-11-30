import sys
from pathlib import Path
from tasks.w1.office import serve
from .ledger import DAYS

if __name__ == "__main__":
    serve(Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3], rounds=DAYS)
