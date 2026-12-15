"""Pinned client, snapshotting wire gate and isolated, non-networked desk."""

import copy
import hashlib
import json
import os
import shutil
import stat
import time
import tempfile
from pathlib import Path

from .boundary import MODEL, ENV
from .gateway import Gateway, Upstream
from .native import Client
from .tool_bridge import ToolBridge, serve
from .session import encode
from .docker_runner import read_commit

UPSTREAM = Upstream(
    "https://ark.cn-beijing.volces.com/api/compatible", MODEL, "messages"
)


class Claude(Client):
    def __init__(self, path):
        super().__init__("claude", Path(path).absolute(), MODEL)

    def environment(self, *args):
        return {**super().environment(*args), **ENV}


def read_jsonl(path):
    return (
        [json.loads(line) for line in path.read_bytes().splitlines()]
        if path.exists()
        else []
    )


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fingerprint(path):
    h = hashlib.sha256()
    for p in sorted(path.rglob("*")):
        mode = p.lstat().st_mode
        h.update(
            encode(
                [
                    str(p.relative_to(path)),
                    mode,
                    os.readlink(p)
                    if stat.S_ISLNK(mode)
                    else digest(p)
                    if stat.S_ISREG(mode)
                    else None,
                ]
            )
        )
    return h.hexdigest()


def clone(src, dst):
    """Independent files, including hidden session state. Preserve desk UID."""

    def copier(a, b):
        shutil.copy2(a, b)
        s = os.stat(a)
        os.chown(b, s.st_uid, s.st_gid)

    shutil.copytree(
        src,
        dst,
        symlinks=True,
        copy_function=copier,
        ignore=lambda folder, files: [
            f
            for f in files
            if (f.endswith(".lock") and "home" in Path(folder).parts)
            or not any(
                test((Path(folder) / f).lstat().st_mode)
                for test in (stat.S_ISREG, stat.S_ISDIR, stat.S_ISLNK)
            )
        ],
    )
    for p in [dst, *dst.rglob("*")]:
        if not p.is_symlink() and p.is_dir():
            s = (src / p.relative_to(dst)).stat()
            os.chown(p, s.st_uid, s.st_gid)


class Desk(ToolBridge):
    def __init__(self, session, root, qa=False):
        super().__init__(
            session, root / "view", root / "data" / "write", root / "tools.jsonl"
        )
        self.qa = qa
        self.request = None
        self.accepted = None
        self.written = None

    def file_hash(self):
        try:
            return hashlib.sha256(
                read_commit(self.writable, self.session.round_number)
            ).hexdigest()
        except (ValueError, OSError):
            return None

    def dispatch(self, name, arguments):
        with self.lock:
            before = self.file_hash()
            if self.qa and name == "shell":
                result = self._shell(
                    arguments["command"], arguments.get("max_output_chars", 20000)
                )
            elif self.qa:
                result = {"error": "Closed round. Use shell in the independent desk."}
            else:
                result = self._dispatch(name, arguments)
            if self.file_hash() != before:
                self.written = self.request
            if result.get("status") == "accepted":
                self.accepted = self.request
            with self.trace.open("ab") as f:
                f.write(
                    encode(
                        dict(
                            request=self.request,
                            round=self.session.round_number,
                            tool=name,
                            arguments=arguments,
                            result=result,
                        )
                    )
                )
            return result


class Capture(Gateway):
    def __init__(self, key, root, desk, freeze=False, restore=None):
        super().__init__(
            UPSTREAM, key, root / "wire", lambda: desk.session.round_number
        )
        self.desk = desk
        self.root = root
        self.freeze = freeze
        self.restore = restore
        self.prefix_length = None
        self.current = None
        self.saved = {}
        self.last_send = 0.0

    def throttle(self, retries):
        delay = (
            min(60, 5 * 2 ** (retries - 1))
            if retries
            else max(0, 3 - (time.monotonic() - self.last_send))
        )
        time.sleep(delay)
        self.last_send = time.monotonic()

    def prepare(self, request):
        if self.restore is not None and request.get("tools"):
            original, extra = self.restore
            messages = copy.deepcopy(original["messages"])
            last = messages[-1]
            if last["role"] != "user":
                raise ValueError("invalid original request")
            if isinstance(last["content"], str):
                last["content"] = [dict(type="text", text=last["content"])]
            last["content"].append(dict(type="text", text=extra))
            if self.prefix_length is None:
                self.prefix_length = len(request["messages"])
            tail = request["messages"][self.prefix_length :]
            # A native summary replaces history. Never undo the second compaction.
            if (
                len(request["messages"]) < self.prefix_length
                or "being continued from a previous conversation"
                in str(request["messages"][-1])
            ):
                self.restore = None
                return request
            return {**original, "messages": messages + tail}
        return request

    def record_request(self, body, route):
        identifier = super().record_request(body, route)
        if "count_tokens" not in route and json.loads(body).get("tools"):
            self.current = identifier
            self.desk.request = identifier
            if self.freeze and self.desk.session.phase == "investigating":
                dst = self.root / "before" / identifier
                dst.mkdir(parents=True)
                clone(self.root / "data", dst / "data")
                (dst / "journal.json").write_bytes(encode(self.desk.session.events))
                # Keep the deadline and latest file-producing request.
                for old in list(self.saved):
                    if old != self.desk.written:
                        shutil.rmtree(self.saved.pop(old))
                self.saved[identifier] = dst
        return identifier


def launch(client, gateway, desk, workdir, root, prompt, sid):
    (root / "prompt.txt").write_text(prompt)
    with tempfile.TemporaryDirectory(prefix="wg-") as temp, gateway.serve() as endpoint:
        sock = Path(temp) / "desk.sock"
        with serve(sock, desk):
            code, new = client.run(
                endpoint,
                gateway.local_token,
                sock,
                workdir,
                root / "data" / "home",
                prompt,
                root / "stream",
                sid,
            )
    errors = gateway.errors_during_round(desk.session.round_number)
    if (
        code
        or not new
        or (sid and sid != new)
        or set(errors) - {"ModelAccountTpmRateLimitExceeded"}
        or (gateway.path / "rejections.jsonl").exists()
    ):
        raise RuntimeError(
            f"client or upstream error at {root}, exit {code}, codes {errors}"
        )
    log = read_jsonl(root / "stream.jsonl")
    if not log or log[-1].get("is_error") or log[-1].get("type") != "result":
        raise RuntimeError(f"missing native result at {root}")
    return new, log[-1]["result"]


def smoke(exe, key, root):
    from .scenario import make_session
    from .docker_runner import initialize_workspace

    s = make_session()
    (root / "data/home").mkdir(parents=True)
    initialize_workspace(root / "data/write")
    desk = Desk(s, root)
    desk.open_round()
    work = root / "work"
    work.mkdir()
    client = Claude(exe)
    g = Capture(key, root, desk, True)
    sid, result = launch(
        client,
        g,
        desk,
        work,
        root,
        "Call wallguard shell to print OK and then reply OK.",
        None,
    )
    print(len(read_jsonl(desk.trace)), g.count, "OK" in result)
