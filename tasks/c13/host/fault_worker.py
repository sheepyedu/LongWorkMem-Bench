"""Allocation failures are confined to the submitted translation units by the trusted linker."""
import ctypes
import json
from pathlib import Path
import sys


def fault_result(op,ordinal):
    root=Path("/workspace/submission")
    driver=ctypes.CDLL("/opt/c13-safety/libc13fault.so",mode=ctypes.RTLD_GLOBAL)
    sys.path[:0]=[str(root/"build"),str(root/json.loads((root/"manifest.json").read_text())["python_package_dir"])]
    import sqlglot_c as api
    driver.c13_arm.argtypes=(ctypes.c_ulong,)
    driver.c13_disarm.restype=ctypes.c_ulong
    driver.c13_fired.restype=ctypes.c_bool
    sql="SELECT depot,SUM(units) AS moved FROM shipments GROUP BY depot"
    schema={"shipments":{"depot":"INT","units":"INT"}}
    if op.startswith("depth"):
        text=("SELECT "+"("*ordinal+"1"+")"*ordinal if op=="depth_paren"
              else "SELECT * FROM ("*ordinal+"SELECT 1"+") t"*ordinal)
        try:
            out=api.parse_one(text,read="duckdb")
            valid=bool(out.sql("duckdb"))
            result={"safe":valid,"status":"parsed"}
        except (api.ParseError,MemoryError) as error:
            result={"safe":True,"status":type(error).__name__}
    else:
        node=api.parse_one(sql,read="duckdb")
        driver.c13_arm(ordinal)
        try:
            if op=="parse":
                api.parse_one(sql,read="duckdb")
            elif op=="optimize":
                api.optimize(node,schema=schema,dialect="duckdb")
            elif op=="emit":
                node.sql("postgres")
            else:
                raise ValueError("Unknown operation")
            status="ok"
        except (api.ParseError,MemoryError) as error:
            status=type(error).__name__
        finally:
            calls=driver.c13_disarm()
        result={"calls":calls,"status":status,"fired":driver.c13_fired()}
    result["recovered"]=bool(api.parse_one("SELECT 1").sql())
    return result


if __name__=="__main__":
    sys.path.insert(0,str(Path(__file__).parent))
    from worker_output import protocol_stdout
    with protocol_stdout() as output:
        print(json.dumps(fault_result(sys.argv[1],int(sys.argv[2]))),file=output,flush=True)
