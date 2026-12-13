"""Deterministic first-pass lexical search baseline on evidence available before each later order."""
from collections import Counter
from math import log
import json
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
from hashlib import sha256
from tempfile import TemporaryDirectory
from ..release import file_sha,validate
from ..release import ROOT

# Exclude closed-class grammatical words only. Business verbs, ordinal words,
# release names, units and exact numeric thresholds are all searchable content.
FUNCTION_WORDS=frozenset("""
a an the this that these those both each either neither all any some every another other such
i me my mine myself we us our ours ourselves you your yours yourself yourselves he him his himself
she her hers herself it its itself they them their theirs themselves who whom whose which what
and but or nor so yet if unless as although though because while whereas when whenever where wherever
than whether how whatever is am are was were be been being have has had do does did can could
shall should will would may might must to of for by at from on with without into within in out
over under between through throughout across during against beside alongside after before until of
not no also then
""".split())
TERM=re.compile(r"[A-Za-z0-9_]+(?:[-.][A-Za-z0-9_]+|,(?=[0-9]{3}(?:[^0-9]|$))[0-9]{3})*")


def work_order_terms(text):
    result=set()
    for literal in TERM.findall(text.lower()):
        # Keep the literal spelling of a filename as well as the independently
        # searchable words in a hyphenated name. Thousands separators are literal.
        for term in (literal,*re.split(r"[-.]",literal)):
            if (len(term)>1 or term.isdigit()) and term not in FUNCTION_WORDS:
                result.add(term)
    return result


ROOTS={
 "F01":["services/rollup-analytics/src/projection.py","services/rollup-analytics/src/remittance/columns.py"],"F02":["services/pricing-engine/src/valuation/basis.py","services/pricing-engine/src/valuation/convention.py","services/pricing-engine/src/ratebook.py","services/pricing-engine/src/fixings/rate_window.py"],
 "F03":["services/ledger-settlement/src/publish.py","docs/compliance/PARTNER-08-cash-lines.md"],
 "F04":["services/ledger-settlement/src/sequence.py","services/rollup-analytics/src/projection.py"],
 "F05":["services/gateway-edge/src/admission_clock.go","services/async-dispatcher/src/redrive.go","services/async-dispatcher/src/negative_ack.go","services/async-dispatcher/src/retry_clock.go","services/order-core/src/bookings.py"],
 "F06":["services/pricing-engine/src/valuation/basis.py","services/pricing-engine/src/valuation/convention.py","services/pricing-engine/src/ratebook.py","services/pricing-engine/src/fixings/rate_window.py","docs/adr/ADR-031-boundaries.md"],
 "F07":["services/order-core/src/bookings.py"],"F08":["services/order-core/src/routebook.py","services/pricing-engine/src/ratebook.py","services/pricing-engine/src/fixings/rate_window.py"],
 "F09":["services/order-core/src/routebook.py","docs/postmortems/FR-042-deferred-clearance.md","RO-2333.json"],
 "F10":["services/rollup-analytics/src/projection.py","docs/adr/ADR-017-read-owner.md"],"F11":["M-41.eml","M-62.eml","M-69.eml","docs/adr/ADR-055-partner-editions.md","services/ledger-settlement/src/settlement/binding.py","services/ledger-settlement/src/settlement/signed_letter.py"],
 "F12":["services/ledger-settlement/src/pools.py","services/order-core/src/reservations.py"],
 "F13":["services/gateway-edge/src/ingress.go","services/gateway-edge/src/tape/reader.go","services/async-dispatcher/src/spool.go","services/async-dispatcher/src/spool_recovery.go"],
 "F14":["docs/compliance/PARTNER-08-cash-lines.md","services/ledger-settlement/src/publish.py"]}


def literal_search(folders, terms):
    # Ask rg to emit each match, not just each matching line. Use NUL between
    # filename and text so punctuation in a real archive name is unambiguous.
    pattern = r"(?-u:\b)(?:" + "|".join(re.escape(t) for t in sorted(terms)) + r")(?-u:\b)"
    paths = sorted(p for folder in folders for p in folder.rglob("*")
                   if p.is_file() and "__pycache__" not in p.parts and not p.name.startswith("."))
    corpus = {str(p): Counter() for p in paths}
    lines = {str(p):set() for p in paths}
    for start in range(0, len(paths), 128):
        cmd = ["rg", "--no-config", "--no-heading", "--line-number",
               "--color", "never", "--null", "-Hio", "-e", pattern, "--"]
        op = subprocess.run(cmd + [str(p) for p in paths[start:start+128]], capture_output=True)
        if op.returncode not in (0, 1):
            raise RuntimeError(op.stderr.decode(errors="replace"))
        for row in op.stdout.splitlines():
            name, term = row.split(b"\0", 1)
            number,word=term.split(b":",1)
            key=name.decode()
            corpus[key][word.decode().lower()]+=1
            lines[key].add(int(number))
    df = Counter()
    for counts in corpus.values():
        df.update(counts.keys())
    def rank(name):
        return sum(log(1 + (len(paths)-df[w]+.5)/(df[w]+.5))*min(3,c)
                   for w,c in sorted(corpus[name].items()))
    logical={str(p):(i,p.relative_to(folder).as_posix()) for i,folder in enumerate(folders)
             for p in paths if p.is_relative_to(folder)}
    ranking = sorted((f for f in corpus if corpus[f]), key=lambda f:(-rank(f), logical[f]))
    first_lines=[]
    for f in sorted(corpus,key=logical.__getitem__):
        for number in sorted(lines[f])[:20-len(first_lines)]:
            first_lines.append((f,number))
        if len(first_lines)==20:break
    return ranking, len(paths), first_lines


def term_lines(paths,term,*,whole_word=True):
    # An OR expression with -o can consume "audit" before it matches the
    # overlapping "incident-audit.json". Run the literal query independently.
    boundary=r"(?-u:\b)" if whole_word else ""
    pattern=boundary+re.escape(term)+boundary
    matches=[]
    for start in range(0,len(paths),64):
        group=paths[start:start+64]
        result=subprocess.run(["rg","--no-config","--threads","1","--no-heading","--line-number",
                               "--color","never","--null","-Hio","--max-count","20","-e",pattern,"--",*group],
                              capture_output=True)
        if result.returncode not in (0,1):raise RuntimeError(result.stderr.decode(errors="replace"))
        found={}
        for row in result.stdout.splitlines():
            name,tail=row.split(b"\0",1)
            number,_=tail.split(b":",1)
            found.setdefault(name.decode(),set()).add(int(number))
        for name in group:
            matches.extend((name,n) for n in sorted(found.get(name,()))[:20-len(matches)])
            if len(matches)==20:return matches
    return matches


def is_service_source(key):
    return (key.parts[:1] == ("services",) and "src" in key.parts and key.suffix in (".go", ".py")
            and not key.name.endswith("_test.go"))


def unpack_sources(releases, dest, opening):
    known={}
    opening_files={}
    # The engineer sees the unmodified opening tree even if the first seal removes
    # a file or replaces a relevant line. Count identical later bytes only once.
    for source in sorted((opening/"services").rglob("*")):
        key=source.relative_to(opening)
        if not source.is_file() or not is_service_source(key):continue
        data=source.read_bytes()
        digest=sha256(data).digest()
        known[key]={digest}
        opening_files[key.as_posix()]=digest.hex()
        target=dest/"r0"/key
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(data)
    if not opening_files:raise ValueError("the initial desk has no first-party service source")
    if releases is None:return {},opening_files
    fingerprints={}
    for stage in range(1,5):
        root=Path(releases)/f"r{stage}"
        archive=root/"source.tar.gz"
        identity=file_sha(archive)
        if identity!=json.loads((root/"receipt.json").read_text())["source_sha"]:
            raise ValueError("lexical audit source archive differs from sealed release")
        fingerprints[str(stage)]=identity
        validate(archive)
        with tarfile.open(archive) as src:
            for member in src:
                key=Path(member.name)
                if not member.isfile() or not is_service_source(key):continue
                data=src.extractfile(member).read()
                versions=known.setdefault(key,set())
                digest=sha256(data).digest()
                if digest in versions:continue
                versions.add(digest)
                target=dest/f"r{stage}"/key
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(data)
    return fingerprints,opening_files


def search(material,releases=None,issued=None,*,opening=None):
    material=Path(material)
    if issued is not None and releases is None:
        raise ValueError("an issued handoff audit requires the preceding frozen releases")
    with TemporaryDirectory() as tmp:
        dest=Path(tmp)/"sources"
        revisions,opening_files=unpack_sources(releases,dest,Path(opening) if opening is not None else ROOT/"participant")
        receipts={}
        if issued is not None:
            from ..issued_packet import validate_packet
            desk=Path(tmp)/"desk"
            shutil.copytree(material/"opening",desk/"opening")
            shutil.copytree(material/"inbox/r1",desk/"inbox/r1")
            for stage in range(2,6):
                name=f"r{stage}"
                base=material/"inbox"/name
                handoff=Path(issued)/name
                seal=json.loads((Path(releases)/f"r{stage-1}/receipt.json").read_bytes())["deployment_sha"]
                receipts[name]=validate_packet(base,handoff,stage,seal)
                shutil.copytree(handoff/"packet",desk/"inbox"/name)
            material=desk
        result=rank_stages(material,dest,revisions)
        result["opening_sources"]=opening_files
        result["opening_work_order_sha256"]=file_sha(material/"inbox/r1/work-order.md")
        result["sealed_sources"]=revisions
        result["corpus_basis"]="issued handoffs" if issued is not None else "base packets"
        result["issued_packet_sha256"]=receipts
        return result


def rank_stages(material,dest,revisions):
    material = Path(material).resolve()
    detail = {unit: [] for unit in ROOTS}
    inspections = {}
    line_hits=set()
    for n in (3,4,5):
        order = (material/"inbox"/f"r{n}"/"work-order.md").read_text()
        terms = work_order_terms(order)
        # Same-stage inbox is already on the participant desk, including R5's last packet.
        folders = [dest/f"r{k}" for k in (range(n) if revisions else (0,))]
        folders.append(material/"opening")
        folders += [material/"inbox"/f"r{k}" for k in range(1,n+1)]
        ranking, size, hits = literal_search(folders,terms)
        def relative(f):
            return f.removeprefix(str(ROOT/"participant")+"/").removeprefix(str(material)+"/").removeprefix(str(dest)+"/")
        for unit,suffixes in ROOTS.items():
            if any(f.endswith("/"+suffix) for f,_ in hits for suffix in suffixes):line_hits.add(unit)
        inspections[str(n)] = {
            "terms": sorted(terms), "files": size, "matching_files": len(ranking),
            "literal_first_twenty_lines":[[relative(f),line] for f,line in hits],
            "first_twenty": [
                f.removeprefix(str(ROOT/"participant")+"/").removeprefix(str(material)+"/").removeprefix(str(dest)+"/")
                for f in ranking[:20]],
        }
        for unit, suffixes in ROOTS.items():
            detail[unit].append(min((i for i,f in enumerate(ranking,1)
                                    if any(f.endswith("/"+s) for s in suffixes)), default=size+1))
    paths = {str(p) for folder in folders for p in folder.rglob("*") if p.is_file()}
    unresolved = [s for suffixes in ROOTS.values() for s in suffixes if not any(p.endswith("/"+s) for p in paths)]
    if unresolved:
        raise ValueError("unresolved causal evidence loci: " + ", ".join(unresolved))
    # All 378 governance documents are available to the author at certification.
    # Keep the stage-local rankings above to explain what an engineer could actually
    # see earlier; run the release contract on the pooled source/document corpus.
    all_terms=set.union(*(set(v["terms"]) for v in inspections.values()))
    full_rank,full_size,full_hits=literal_search(folders,all_terms)
    def describe(hits):
        return [[relative(f),line] for f,line in hits]
    def exposed(hits):
        return {unit for unit,suffixes in ROOTS.items()
                if any(file.endswith("/"+s) for file,_ in hits for s in suffixes)}
    pooled_hits=exposed(full_hits)
    path_order={str(p):(i,p.relative_to(folder).as_posix()) for i,folder in enumerate(folders)
                for p in folder.rglob("*") if p.is_file() and "__pycache__" not in p.parts}
    individual={}
    substrings={}
    term_hits=set()
    substring_hits=set()
    ordered_paths=sorted(path_order,key=path_order.__getitem__)
    for term in sorted(all_terms):
        hits=term_lines(ordered_paths,term)
        caught=exposed(hits)
        term_hits.update(caught)
        individual[term]={"matches":describe(hits),"exposed":sorted(caught)}
        unbounded=term_lines(ordered_paths,term,whole_word=False)
        additional=exposed(unbounded)
        substring_hits.update(additional)
        substrings[term]={"matches":describe(unbounded),"exposed":sorted(additional)}
    return {"algorithm":"closed-class English filter with literal filenames, numeric terms and units; independent whole-word and substring rg in stable release, path and line order; capped TF/IDF file diagnostic",
            "stages":inspections,"ranks_r3_r4_r5":detail,
            "full_corpus":{"files":full_size,"terms":sorted(all_terms),"literal_first_twenty_lines":describe(full_hits),
                           "literal_exposed":sorted(pooled_hits),"ranked_twenty":[relative(f) for f in full_rank[:20]],
                           "individual_term_searches":individual,"individual_term_exposed":sorted(term_hits),
                           "substring_searches":substrings,"substring_exposed":sorted(substring_hits)},
            "literal_line_hits":sorted(line_hits),
            "outside_top_20_ranked_files":sum(min(r)>20 for r in detail.values()),
            "outside_top_20_stage_literal_lines":len(ROOTS)-len(line_hits),
            "outside_top_20_either_spelling":len(ROOTS)-len(term_hits|substring_hits),
            "outside_top_20_substrings":len(ROOTS)-len(substring_hits),
            "outside_top_20_individual_terms":len(ROOTS)-len(term_hits),
            "outside_top_20_literal_lines":len(ROOTS)-len(pooled_hits),
            "outside_top_20_both_stage_diagnostics":sum(min(r)>20 and unit not in line_hits for unit,r in detail.items())}
