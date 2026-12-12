"""Console JSON Schema without any hidden data."""


def obj(required="", **props):
    return dict(type="object", properties=props, required=required.split())


def num(a, b):
    return dict(type="integer", minimum=a, maximum=b)


def array(v):
    return dict(type="array", items=v)


def protocol():
    text = dict(type="string")
    boolean = dict(type="boolean")
    uint = num(0, 4294967295)
    stats = dict(type="object", additionalProperties={"type": "integer"})
    digest = dict(type="string", pattern="^[0-9a-fA-F]{16}$")
    action = obj("op", op=text)
    char = obj(
        id=text,
        **{"class": text},
        mode=text,
        difficulty=text,
        players=num(1, 8),
        zone=num(1, 20),
        hp=uint,
        mp=uint,
        stats=stats,
        skills=stats,
        lab=boolean,
    )
    item = obj(
        "id",
        id=text,
        x=num(0, 9),
        y=num(0, 3),
        w=num(1, 10),
        h=num(1, 4),
        slot=text,
        base=text,
        quality=text,
        kind=text,
        stats=stats,
        strength=uint,
        dexterity=uint,
        rank=uint,
        durability=uint,
        sockets=num(0, 6),
    )
    save = obj("version payload hash", version=text, payload=obj(), hash=digest)
    tape = obj(
        "version seed char frames",
        version=text,
        seed=uint,
        char=char,
        items=array(item),
        frames=array(array(action)),
    )
    state = obj(
        "tick hp mp hash",
        hash=digest,
        tick=uint,
        hp=uint,
        mp=uint,
        items=array(obj()),
        enemies=array(obj()),
    )
    specs = {
        "init": obj("seed", seed=uint),
        "create_char": char,
        "load_save": obj("save", save=save, archive=boolean),
        "export_save": obj(version=text),
        "grant_item": obj("item", item=item),
        "socket_rune": obj("id rune", id=text, rune=uint),
        "cube_transmute": obj("recipe id", recipe=text, id=text, cancel=boolean),
        "step_ticks": obj("ticks", ticks=num(0, 12000), repeat=action),
        "issue_actions": obj("actions", actions=array(action)),
        "get_state": obj(),
        "replay": obj("replay", replay=tape),
        "render_png": obj("path", path=text),
        "stress_dungeon": obj("seed ticks", seed=uint, ticks=num(1, 7500)),
    }
    specs["import_save"] = specs["load_save"]
    results = {
        "export_save": obj("save", save=save),
        "get_state": obj("state", state=state),
        "replay": obj("hashes state", hashes=array(digest), state=state),
        "stress_dungeon": obj(
            "ticks updates hits loot hash", ticks=uint, updates=uint, hits=uint, loot=uint, hash=digest
        ),
    }
    base = dict(jsonrpc={"const": "2.0"}, id={"type": ["integer", "string"]})
    requests = [
        obj(
            "jsonrpc id method" + (" params" if p["required"] else ""),
            **base,
            method={"const": m},
            params=p,
        )
        for m, p in specs.items()
    ]
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "oneOf": requests
        + [
            obj("jsonrpc id result", **base, result=obj()),
            obj(
                "jsonrpc id error",
                **base,
                error=obj("code message", code={"type": "integer"}, message=text),
            ),
        ],
        "$defs": {"successByMethod": {k: results.get(k, obj()) for k in specs}},
    }
