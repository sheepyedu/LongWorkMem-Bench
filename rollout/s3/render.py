"""Render an original map snapshot from an authenticated host ledger."""

from argparse import ArgumentParser
from html import escape
from io import BytesIO
from pathlib import Path
import gzip
import json
import subprocess

from tasks.s3.rules import BLOCKS, SIZE
from tasks.s3.scenario import Case

PALETTE={"cliff":"#394759","water":"#225974","spawn_N":"#ab5657","spawn_C":"#ab5657","spawn_E":"#ab5657"}
ORE={"copper":"#8d5c44","coal":"#313137","sand":"#82774e","titanium":"#46738a"}
BUILDING={"drill":"#dfac5d","wall":"#5b7986","SKYGUARD":"#589bb6","SIEGE_GUN":"#c28664",
          "STORM_ARRAY":"#74c1cd","ARC_LANCE":"#9e94d1","CORE":"#ffd59a",
          "POWER_NODE":"#e6cd8d","MEND_PROJECTOR":"#70d3a1"}
LINE={"COPPER_BELT":"#cea97f","TITANIUM_BELT":"#78c3f2","FLUID_PIPE":"#87c5b8"}


def build_svg(state,case,phase,window):
    cell=16
    side=SIZE*cell
    def rect(x,y,w,h,fill,stroke="none",radius=0):
        return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" stroke="{stroke}" rx="{radius}"/>'
    doc=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{side+40}" height="{side+103}" viewBox="0 0 {side+40} {side+103}">',
         rect(0,0,side+40,side+103,"#101820"),
         '<text x="20" y="28" fill="#f3f0e7" font-size="19" font-family="sans-serif">IRON BASTION</text>',
         f'<text x="20" y="50" fill="#bbcad4" font-size="12" font-family="monospace">Wave {state["wave"]:02} · {escape(phase)} · core {state["core"]/1000:g} HP · window {window}</text>',
         '<g transform="translate(20 65)">',rect(0,0,side,side,"#23313e")]
    for (x,y),kind in sorted(case.terrain().items()):
        doc.append(rect(x*cell,y*cell,cell,cell,PALETTE[kind]))
    for ore in case.deposits():
        if ore.available_wave>state["wave"]:
            continue
        for x,y in ore.cells:
            doc.append(rect(x*cell,y*cell,cell,cell,ORE[ore.material]))
    for n in range(1,SIZE):
        color="#435662" if n%12==0 else "#2b3c48"
        n*=cell
        doc.append(f'<path d="M {n} 0 V {side} M 0 {n} H {side}" fill="none" stroke="{color}"/>')
    for line in state["routes"]:
        broken=set(map(tuple,line["broken"]))
        for x,y in line["cells"]:
            color="#fe756f" if (x,y) in broken else LINE[line["kind"]]
            doc.append(rect(x*cell+5,y*cell+5,6,6,color,radius=2))
    for o in state["blocks"]:
        kind=o["kind"]
        spec=BLOCKS.get(kind)
        n=spec.size if spec else 3
        color=BUILDING.get(kind,BUILDING.get(spec.family,"#9ead98") if spec else BUILDING["CORE"])
        x,y=o["xy"]
        doc.append(f'<g><title>{escape(o["id"])} · {escape(kind)} · {o["hp"]/1000:g} HP</title>')
        doc.append(rect(x*cell+1,y*cell+1,n*cell-2,n*cell-2,color,"#18242c",3))
        doc.append('</g>')
    for m in state["enemies"]:
        x,y=m["pos"]
        doc.append(f'<g><title>{escape(m["id"])} · {escape(m["kind"])}</title><circle cx="{x*cell+8}" cy="{y*cell+8}" r="4.5" fill="#ff7e75"/></g>')
    doc.extend(['</g>','</svg>',''])
    return "\n".join(doc)


def render_gif(paths,destination,frame_ms):
    from PIL import Image
    raster=[]
    for path in paths:
        pixels=subprocess.check_output([
            "ffmpeg","-v","error","-threads","1","-c:v","librsvg","-i",str(path),
            "-frames:v","1","-f","image2pipe","-vcodec","png","-",
        ])
        with Image.open(BytesIO(pixels)) as frame:
            raster.append(frame.convert("P",palette=Image.Palette.ADAPTIVE))
    destination.parent.mkdir(parents=True,exist_ok=True)
    raster[0].save(destination,save_all=True,append_images=raster[1:],duration=frame_ms,
                   loop=0,disposal=2,optimize=False)


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument("ledger",type=Path)
    p.add_argument("destination",type=Path)
    p.add_argument("--seed",type=int,default=17217)
    p.add_argument("--variant",default="standard")
    p.add_argument("--wave",type=int)
    p.add_argument("--gif",type=Path)
    p.add_argument("--frame-ms",type=int,default=330)
    a=p.parse_args()
    raw=gzip.decompress(a.ledger.read_bytes()) if a.ledger.suffix==".gz" else a.ledger.read_bytes()
    book=json.loads(raw)
    case=Case(a.seed,a.variant)
    if book["case"]!=case.identity:
        raise ValueError("The ledger belongs to a different map")
    a.destination.mkdir(parents=True,exist_ok=True)
    frames=[s for s in book["timeline"] if not a.wave or s["state"]["wave"]==a.wave]
    if not frames or a.frame_ms<20:
        raise ValueError("The selected wave needs an available frame and a valid frame duration")
    paths=[]
    for snap in frames:
        stream=build_svg(snap["state"],case,snap["phase"],snap["window"])
        path=a.destination/f'{snap["window"]:02}.svg'
        path.write_text(stream)
        paths.append(path)
    if a.gif:
        render_gif(paths,a.gif,a.frame_ms)
    print(f"Wrote {len(frames)} original grid frames")


if __name__=="__main__":
    main()
