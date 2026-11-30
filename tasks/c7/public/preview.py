"""Preview a release independently of an adapter.py left in the developer checkout."""
import argparse,os,runpy,sys
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument("stage",type=int)
p.add_argument("--release",type=Path,help="the directory produced by build.sh")
args=p.parse_args()
release=args.release or os.environ.get("RANK_RELEASE")
if not release:
    paths=os.environ.get("PYTHONPATH","").split(os.pathsep)
    release=next((v for v in paths if v and (Path(v)/"adapter.py").is_file()),None)
if release:
    release=Path(release).resolve(strict=True)
    sys.path.insert(0,str(release))
import adapter
if release and not Path(adapter.__file__).resolve().is_relative_to(release):
    raise RuntimeError("preview imported an adapter outside the requested release")
adapter.load(args.stage)
case=runpy.run_path(str(Path(__file__).with_name("previews")/f"r{args.stage}.py"))
out=adapter.apply(args.stage,case["frame"],case["request"])
assert out.dtype==case["frame"].dtype and out.shape==case["shape"]
print("adapter",adapter.__file__,"shape",out.shape,"dtype",out.dtype,"sum",int(out.sum()))
