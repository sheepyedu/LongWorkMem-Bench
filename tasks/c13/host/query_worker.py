"""One candidate process in the disconnected verifier. It receives inputs and no expected values."""
import ctypes
import gc
import importlib
import json
import mmap
import os
from pathlib import Path
import resource
import sys
import time

ROOT=Path("/workspace/submission")
DRIVERS=Path(__file__).parent


def edges(node):
    # Use a stable public node representation; retain intermediate scopes and branch edges.
    work=[node]
    visited=set()
    result=set()
    def label(n):
        expr=n.expression
        if type(expr).__name__=="Table":
            return str(expr.name)+"."+str(n.name).rsplit(".",1)[-1]
        return str(n.name)
    while work:
        parent=work.pop()
        if id(parent) in visited:
            continue
        visited.add(id(parent))
        if len(visited)>20000:
            raise ValueError("Oversized lineage graph")
        for child in parent.downstream:
            result.add((label(parent),label(child)))
            work.append(child)
    return sorted(result)


def evaluate(api,op,c):
    if op=="transpile":
        result=api.transpile(c["sql"],read=c["read"],write=c["write"])
        if not isinstance(result,list) or len(result)!=1 or type(result[0]) is not str:
            raise ValueError("Expected one generated statement")
        return result[0]
    if op=="parse":
        return api.parse_one(c["sql"],read=c["read"]).sql(c.get("write",c["read"]))
    if op=="optimize":
        kwargs={"dialect":c["read"],"schema":c.get("schema")}
        if c.get("rules"):
            kwargs["rules"]=c["rules"]
        return api.optimize(c["sql"],**kwargs).sql(c.get("write","duckdb"))
    if op=="lineage":
        return edges(api.lineage(c["column"],c["sql"],schema=c["schema"],dialect=c["read"]))
    if op=="type":
        expr=api.annotate_types(api.parse_one(c["sql"],read=c["read"]),schema=c["schema"])
        return [n.type.sql("duckdb") for n in expr.selects]
    if op=="execute":
        table=api.execute(c["sql"],tables=c["tables"])
        if not isinstance(table.columns,(list,tuple)) or not all(isinstance(name,str) for name in table.columns):
            raise ValueError("Expected ordered column names")
        rows=[]
        for row in table.rows:
            if not isinstance(row,(list,tuple)) or len(row)!=len(table.columns):
                raise ValueError("Expected one cell per output column")
            rows.append(list(row))
        return {"columns":list(table.columns),"rows":rows}
    if op=="diagnostic":
        try:
            api.parse_one(c["sql"],read=c["read"])
        except api.ParseError as e:
            return {k:e.errors[0].get(k) for k in ("line","col","highlight","start_context","end_context")}
        return None
    if op=="cache":
        cache=DRIVERS/"frozen_v1"/c["file"]
        tree=api.load_sgast(str(cache))
        sql=tree.sql(c["write"])
        out=api.optimize(tree,schema=c["schema"],dialect=c["read"]).sql(c["write"])
        return {"sql":sql,"optimized":out,"edges":edges(api.lineage(c["column"],tree,schema=c["schema"],dialect=c["read"]))}
    if op=="callback":
        seen=[]
        # A private plugin provides a fresh expression through the documented registration ABI.
        if c["kind"]=="dialect":
            class Customer(api.Dialect):
                def expand(self,token):
                    if token==c["token"]:
                        seen.append(token)
                        return api.parse_one(c["replacement"])
                    return None
            api.register_dialect(c["name"],Customer)
            value=api.parse_one(c["sql"],read=c["name"]).sql("duckdb")
        else:
            def callback(node,bridge):
                seen.append(type(node).__name__)
                if c.get("raise") and len(seen)==1:
                    raise LookupError("customer retry")
                return bridge.parse_one(c["replacement"])
            api.register_rule(c["name"],callback)
            try:
                if c.get("raise"):
                    try:
                        api.optimize(c["sql"],rules=[c["name"]])
                    except LookupError:
                        pass
                    else:
                        raise ValueError("Callback exception lost")
                value=api.optimize(c["sql"],rules=[c["name"]]).sql("duckdb")
            finally:
                api.unregister_rule(c["name"])
        return {"sql":value,"calls":len(seen)}
    if op=="cpu":
        from cpu_profile import measure
        def parse_and_render(sql):
            return api.parse_one(sql,read="duckdb").sql("duckdb")
        supported=[]
        for sql in c["statements"]:
            try:
                result=parse_and_render(sql)
            except (NotImplementedError,getattr(api,"ParseError",NotImplementedError)):
                continue
            if isinstance(result,str) and result.strip():
                supported.append(sql)
        if not supported:
            return None
        def workload():
            end=time.process_time()+1.0
            while time.process_time()<end:
                for sql in supported:
                    parse_and_render(sql)
        paths=[str(ROOT/path) for path in c["libraries"]]
        result=measure(DRIVERS/"cpu_sampler.so", paths,workload,details=True)
        return {"hits":result[0],"samples":result[1],"runtime_in_core":result[2],
                "workload_coverage":len(supported)/len(c["statements"])}
    if op=="steady":
        for i in range(c["iterations"]):
            tree=api.parse_one(c["sql"],read="duckdb")
            optimized=api.optimize(tree,dialect="duckdb",schema=c["schema"])
            del optimized,tree
        gc.collect()
        return {"ru_maxrss":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    if op=="serialization":
        # Only the host computes the digest. Keep the trusted reader inside the already
        # loaded runtime so its own helper imports do not look like submitted ELF loads.
        output=Path("/tmp")/("roundtrip-"+os.urandom(16).hex()+".sgast")
        try:
            tree=api.parse_one(c["sql"],read=c["read"])
            api.dump_sgast(tree,str(output))
            with output.open("rb") as f:
                data=f.read((4<<20)+1)
            if not data.startswith(b"SGAST_V1") or len(data)>4<<20:
                raise ValueError("Invalid archive")
            return data.hex()
        finally:
            output.unlink(missing_ok=True)
    if op=="fuzz":
        sql=c.get("sql")
        if sql is None:
            sql=bytes.fromhex(c["bytes"])
        try:
            parsed=api.parse_one(sql,read=c["read"])
            if parsed is None:
                return {"status":"empty"}
            rendered=parsed.sql(c.get("write","duckdb"))
            return {"status":"parsed","characters":len(rendered)}
        except (ValueError,UnicodeError,MemoryError,api.ParseError) as error:
            return {"status":"rejected","exception":type(error).__name__}
    raise ValueError("Unknown verifier operation")


def serve():
    sys.path.insert(0,str(DRIVERS))
    from import_trap import install
    from worker_output import protocol_stdout
    import cpu_profile
    ctypes.CDLL(str(DRIVERS/"cpu_sampler.so"))
    install(3)
    manifest=json.loads((ROOT/"manifest.json").read_text())
    with (DRIVERS/"measurement-start").open("rb") as f, mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as marker:
        if marker[:]!=b"C13":
            raise RuntimeError("Invalid verifier boundary")
    sys.path[:0]=[str(ROOT/manifest["python_package_dir"]),str(ROOT/"build")]
    with protocol_stdout() as output:
        try:
            ctypes.CDLL(str(ROOT/"build/libsqlglot_c.so"))
            api=importlib.import_module("sqlglot_c")
            if not Path(api.__file__).resolve().is_relative_to(ROOT):
                raise ImportError("Module outside submitted tree")
        except Exception as e:
            print(json.dumps({"ready":False,"candidate_load_error":type(e).__name__}),file=output,flush=True)
            return
        print(json.dumps({"ready":True}),file=output,flush=True)
        for line in sys.stdin:
            try:
                request=json.loads(line)
                result=evaluate(api,request["op"],request["case"])
                reply=json.dumps({"value":result},allow_nan=False)
            except Exception as exc:
                reply=json.dumps({"exception":type(exc).__name__})
            print(reply,file=output,flush=True)


if __name__=="__main__":
    serve()
