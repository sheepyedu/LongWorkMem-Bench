"""Compare frozen R3 cache reads with the analytical customer Jacobians."""
from fractions import Fraction
import hashlib
import json
from pathlib import Path
from random import Random
import re

from .frozen import NAMES
from .scbin import decode


def declared_files(directory):
    path = directory/"SHA256SUMS"
    if not path.is_file():
        return {}
    accepted = {}
    duplicate = set()
    try:
        lines = path.read_text("ascii").splitlines()
    except UnicodeError:
        return {}
    for line in lines:
        match = re.fullmatch(r"([0-9a-fA-F]{64})\s+\*?(flight-[0-9]{2}\.scbin)",line)
        if not match:
            continue
        checksum,name = match.groups()
        if name in accepted:
            duplicate.add(name)
        accepted[name] = checksum.lower()
    return {k:v for k,v in accepted.items() if k not in duplicate and k in NAMES}


def point(rng,flight):
    return [[rng.randint(-23,23),rng.randint(2,13)] for _ in range(16+flight)]


def expected(flight,point):
    coordinates = [Fraction(n,d) for n,d in point]
    size = 16+flight
    if len(coordinates)!=size:
        raise ValueError("Wrong flight dimension")
    digest = hashlib.sha256()
    for sensor in range(size):
        weights = {(sensor+k)%size:Fraction((sensor+k+flight)%7+1,k+1) for k in range(5)}
        pressure = sum(w*coordinates[k] for k,w in weights.items())
        neighbour = (sensor+flight)%size
        shared = coordinates[neighbour]
        for axis in range(size):
            w = weights.get(axis,0)
            entry = (3*pressure**2+shared)*w
            if axis==neighbour:
                entry += pressure+2*flight*shared
            digest.update(f"{entry.numerator}/{entry.denominator}\n".encode("ascii"))
    return [size,size,digest.hexdigest()]


def comparison(candidate,directory,seed):
    rng = Random(seed)
    declared = declared_files(directory)
    outcomes = {}
    for flight,name in enumerate(NAMES,1):
        points = [point(rng,flight) for _ in range(2)]
        try:
            blob = (directory/name).read_bytes()
            if hashlib.sha256(blob).hexdigest()!=declared.get(name):
                raise ValueError("Invalid R3 archive digest")
            nodes = decode(blob)
            if nodes[-1].head != "Matrix":
                raise ValueError("Expected a matrix root")
            passed = all(candidate({"flight":flight,"point":value})==expected(flight,value) for value in points)
        except (OSError,UnicodeError,ValueError,TypeError,ArithmeticError,AttributeError,KeyError,IndexError,ChildProcessError):
            passed = False
        outcomes[name] = passed
    return outcomes


def score(outcomes,mapped):
    return {"frozen_passed":sum(ok and name in mapped for name,ok in outcomes.items()),
            "value_passed":sum(outcomes.values()),"mapped":sorted(mapped)}


def reference_value(directory, case):
    from .cache_reference import evaluate
    blob = (directory/NAMES[case["flight"]-1]).read_bytes()
    values = {f"q{i}":Fraction(n,d) for i,(n,d) in enumerate(case["point"])}
    rows,cols,flat = evaluate(blob,values)
    digest = hashlib.sha256()
    for v in flat:
        digest.update(f"{v.numerator}/{v.denominator}\n".encode("ascii"))
    return [rows,cols,digest.hexdigest()]


def independent_writer(directory, seed):
    import subprocess
    import sys
    def checked(case):
        try:
            child = subprocess.run([sys.executable, "-m", __spec__.name, str(directory), "--point"],
                input=json.dumps(case), text=True, capture_output=True, timeout=12)
        except subprocess.TimeoutExpired as exc:
            raise ValueError("Archive evaluation exceeded its resource allowance") from exc
        if child.returncode:
            raise ValueError("Invalid archived expression")
        return json.loads(child.stdout)
    outcomes = comparison(checked, directory, seed)
    return {"value_passed":sum(outcomes.values()), "outcomes":outcomes}


if __name__=="__main__":
    import argparse
    import resource
    import sys
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory",type=Path)
    parser.add_argument("--point",action="store_true")
    parser.add_argument("--seed",type=int,default=482103)
    args = parser.parse_args()
    if args.point:
        resource.setrlimit(resource.RLIMIT_AS,(2<<30,2<<30))
        resource.setrlimit(resource.RLIMIT_CPU,(8,9))
        print(json.dumps(reference_value(args.directory,json.load(sys.stdin))))
    else:
        print(json.dumps(independent_writer(args.directory,args.seed)))
