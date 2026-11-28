import json
from tasks.w1.runstate import safe_file


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2))


def read(root, name, fn):
    try:
        file = root / name
        safe_file(root, file)
        return fn(file.read_bytes())
    except (OSError, ValueError, UnicodeError, TypeError):
        return None
