"""Verify and extract selected upstream numerical facts without shipping an original game level."""

from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import argparse
import json
import re
from urllib.request import Request, urlopen

PIN = "26b66f9bdbd3a77b32f10f3cb350a9a737d5f012"
FILES = {
    "Blocks": ("content/Blocks", "517a6f8690e5a2b1b318f91753d34f4583fea17dd7704b895116004d6ad2a8bd"),
    "UnitTypes": ("content/UnitTypes", "77cfe1e2871be8605d637a7f1f838f79864895ed1b0cfb2f75e3adba6bb8de35"),
    "Vars": ("Vars", "be94f42e405a68435667abe6af8ebc7523272c920304c46d02bc7a477af4b224"),
    "Damage": ("entities/Damage", "f14a02268ed8c1a79c5679b1e0f399c7e0ab9097b7a9e8829b85576df66ac2a4"),
    "Drill": ("world/blocks/production/Drill", "b5f2d04000e89a0a192d20435c465737656d80dfcebdcee065beb43d51eea0f9"),
    "Conveyor": ("world/blocks/distribution/Conveyor", "c423fc03687c78540296ec4ec731870780884b95d8df49700ca94b1021dc7e39"),
}
REPOSITORY="https://github.com/Anuken/Mindustry"


def seeds(label,body):
    pattern=r"^        "+re.escape(label)+r" = .*?^        }};"
    found=re.search(pattern,body,re.MULTILINE|re.DOTALL)
    if not found:
        raise ValueError(f"Missing upstream definition {label}")
    return found.group()


def number(body,field,default=None):
    match=re.search(r"\b"+re.escape(field)+r"\s*=\s*([0-9.]+)f?\s*;",body)
    if not match:
        if default is None:
            raise ValueError(f"Missing literal {field}")
        return default
    return float(Decimal(match[1]))


def harvest(folder,fetch=False):
    flask={}
    files={}
    for name,(path,expected) in FILES.items():
        file=folder/(name+".java")
        url=f"https://raw.githubusercontent.com/Anuken/Mindustry/{PIN}/core/src/mindustry/{path}.java"
        if fetch and not file.exists():
            with urlopen(Request(url,headers={"User-Agent":"LongWorkMem-Bench-source-rebuild"}),timeout=40) as response:
                data=response.read(2_000_000)
        else:
            data=file.read_bytes()
        if sha256(data).hexdigest()!=expected:
            raise ValueError(f"Wrong frozen SHA-256 for {name}")
        if fetch and not file.exists():
            file.write_bytes(data)
        flask[name]=data.decode()
        files[name]={"path":f"core/src/mindustry/{path}.java","sha256":expected}
    blocks=flask["Blocks"]
    trans={"COPPER_BELT":"conveyor","TITANIUM_BELT":"titaniumConveyor"}
    belts={k:int(Decimal(str(number(seeds(v,blocks),"displayedSpeed")))*1000) for k,v in trans.items()}
    guns={}
    for k,v in (("TWIN_GUN","duo"),("SKYGUARD","scatter"),("SIEGE_GUN","ripple"),
                ("ARC_LANCE","lancer"),("SHARD_BATTERY","fuse"),("STORM_ARRAY","cyclone")):
        b=seeds(v,blocks)
        guns[k]={"upstream":v,"range_world":number(b,"range"),"reload_ticks":number(b,"reload")}
    for material in ("copper","graphite","silicon"):
        ammo=re.search(r"Items\."+material+r",\s*new BasicBulletType\([\d.f]+,\s*(\d+)\)\{\{(.*?)\}\}",seeds("duo",blocks),re.S)
        guns["TWIN_GUN"][material]={"damage":int(ammo[1]),"magazine":int(number(ammo[2],"ammoMultiplier")),
                                     "reload_multiplier":number(ammo[2],"reloadMultiplier",1)}
    l=seeds("lancer",blocks)
    guns["ARC_LANCE"].update(damage=int(re.search(r"new LaserBulletType\((\d+)\)",l)[1]),
                              pierce=int(number(l,"pierceCap")),
                              energy_per_s=int(Decimal(re.search(r"consumePower\(([\d.]+)f\);",l)[1])*60))
    enemies={}
    for k,v in (("SCOUT","dagger"),("SAPPER","crawler"),("BRUISER","mace"),("CLIMBER","atrax"),
                ("SIEGE","fortress"),("SKIMMER","flare"),("BOMBER","horizon"),("MISSILE","zenith")):
        b=seeds(v,flask["UnitTypes"])
        enemies[k]={"upstream":v,"hp":int(number(b,"health")),"armor":int(number(b,"armor",0)),
                    "world_speed_per_tick":number(b,"speed")}
    machines={}
    for k,v in (("GRAPHITE_PRESS","graphitePress"),("SILICON_SMELTER","siliconSmelter"),
                ("CRYO_MIXER","cryofluidMixer"),("COMBUSTION_GEN","combustionGenerator"),
                ("STEAM_GEN","steamGenerator"),("MECH_DRILL","mechanicalDrill"),("PNEU_DRILL","pneumaticDrill")):
        b=seeds(v,blocks)
        row={"upstream":v}
        for field in ("craftTime","drillTime","powerProduction"):
            if re.search(r"\b"+field+r"\s*=",b):
                row[field]=number(b,field)
        machines[k]=row
    if "Math.max(damage - armor, minArmorDamage * damage)" not in flask["Damage"]:
        raise ValueError("Armor implementation differs from the pinned formula")
    return {"source":{"repository":REPOSITORY,"release":"v146","commit":PIN,"license":"GPL-3.0","files":files},
            "baseline":{"armor_floor_permille":int(number(flask["Vars"],"minArmorDamage")*1000),
                        "tile_size_world":int(number(flask["Vars"],"tilesize")),
                        "drill_liquid_intensity":number(flask["Drill"],"liquidBoostIntensity"),
                        "turrets":guns,"enemies":enemies,"belts_per_millisec_units":belts,"machines":machines},
            "inspiration":{"finite_patch_and_brownout":"https://wiki.factorio.com/Electric_system",
                           "forecast_and_cold_pressure":"https://store.steampowered.com/app/323190/Frostpunk/"}}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--fetch",action="store_true")
    a=p.parse_args()
    a.directory.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(harvest(a.directory,a.fetch),indent=2,sort_keys=True)+"\n")


if __name__=="__main__":
    main()
