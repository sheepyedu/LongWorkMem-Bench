"""Build the participant JSON Schema. Each command has an explicit request/response pair."""

import json
from pathlib import Path


def obj(fields, required=None, extra=True):
    return dict(
        type="object",
        properties=fields,
        required=list(fields if required is None else required),
        additionalProperties=extra,
    )


def seq(item):
    return dict(type="array", items=item)


def enum(values):
    return dict(enum=values.split())


def integer(lo=0, hi=2147483647):
    return dict(type="integer", minimum=lo, maximum=hi)


def fields(names, t):
    return dict.fromkeys(names.split(), t)


N, S, B, I = dict(type="number"), dict(type="string", minLength=1), dict(type="boolean"), integer()
H = dict(type="string", pattern="^[0-9a-f]{16}$")
kit = obj(
    dict(
        fighter=enum("nova pierce"),
        armor=enum("aegis valkyrie"),
        sub=enum("missile emp"),
        wingman=enum("interceptor prism"),
    )
)
init = dict(seed=I, ruleset=enum("classic season"), mode=enum("campaign endless"), loadout=kit)
player = obj(
    fields(
        "x y coreRadius grazeRadius hp maxHp shield maxShield weaponLv overdriveMs invincibleMs bombs",
        N,
    )
    | dict(loadout=kit)
)
boss = obj(
    fields("x y phaseIndex maxPhases coreHp coreMaxHp shieldReduction invincibleMs", N)
    | dict(id=S, parts=seq(obj(dict(id=S, x=N, y=N, hp=N, destroyed=B))))
)
entity = obj(dict(id=S, kind=S) | fields("x y vx vy radius damage hp", N))
state = obj(
    dict(
        ruleset=init["ruleset"],
        mode=init["mode"],
        stage=integer(1, 3),
        phase=enum("playing boss_intro boss_fight won lost"),
        sandbox=B,
        player=player,
        boss={"anyOf": [boss, dict(type="null")]},
        wingmen=seq(obj(dict(side=enum("left right"), x=N, y=N, blockCount=I, cooldownMs=N))),
        lasers=seq(obj(dict(id=S, state=enum("warning active")) | fields("x1 y1 x2 y2 remainMs", N))),
        hudRects=seq(obj(fields("x y width height", N))),
    )
    | fields("score frame grazeCount combo wave shieldEarned charge", I)
    | fields("enemies playerBullets enemyBullets drops", seq(entity))
)
override = obj(
    state["properties"]
    | dict(
        player=obj(player["properties"], []),
        boss={"anyOf": [obj(boss["properties"], []), dict(type="null")]},
    )
    | fields(
        "enemies playerBullets enemyBullets drops",
        seq(obj(entity["properties"], ["id", "kind", "x", "y"])),
    ),
    [],
)
save = obj(dict(version={"const": 1}, ruleset=init["ruleset"], payload=dict(type="object"), checksum=S))
params = dict(frames=integer(1, 36000), input=integer(0, 63))
stress = dict(bullets=integer(1, 5000), frames=params["frames"], seed=I)
commands = dict(
    init=(init, {}),
    load_stage=(dict(stage=integer(1, 3), override=override), {}),
    step=(params, dict(state=state)),
    get_state=({}, dict(state=state)),
    replay=(
        init
        | dict(
            stage=integer(1, 3),
            inputs=seq(dict(type="array", prefixItems=[I, params["input"]], minItems=2, maxItems=2)),
        ),
        dict(state=state, hashes=seq(H)),
    ),
    render_png=(dict(path=S), {}),
    export_save=({}, dict(data=save)),
    import_save=(dict(data=save), {}),
    stress_bench=(
        stress,
        fields(
            "bullets frames updates pairs laserHits pierceHits allocatedBytes",
            dict(type="integer", minimum=0),
        )
        | dict(hash=H),
    ),
)


def build():
    defs = {}
    for cmd, (request, result) in commands.items():
        defs[cmd + "Request"] = obj(
            {"cmd": {"const": cmd}, **request}, ["cmd", "stage"] if cmd == "load_stage" else None, False
        )
        defs[cmd + "Response"] = dict(
            oneOf=[obj({"ok": {"const": True}, **result}), obj({"ok": {"const": False}, "error": S})]
        )
    # Reuse nested definitions to keep the whole schema legible in one desk read.
    aliases = [("State", state), ("Kit", kit), ("Entity", entity), ("Save", save)]

    def fold(obj, skip=None):
        for name, typ in aliases:
            if name != skip and obj is typ:
                return {"$ref": "#/$defs/" + name}
        if isinstance(obj, list):
            return [fold(x) for x in obj]
        if isinstance(obj, dict):
            return {k: fold(v) for k, v in obj.items()}
        return obj

    defs = fold(defs) | {name: fold(typ, name) for name, typ in aliases}
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$defs": defs,
        "oneOf": [{"$ref": "#/$defs/" + cmd + "Request"} for cmd in commands],
    }


if __name__ == "__main__":
    Path(__file__).with_name("offline").joinpath("protocol.json").write_text(
        json.dumps(build(), separators=(",", ":")) + "\n"
    )
