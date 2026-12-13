"""Issue public HarborStore data using the learner's prior handovers."""
import json
import struct
import zlib

def frame(lsn, writes):
    data = json.dumps(dict(lsn=lsn,writes=writes),separators=(",",":")).encode()
    return struct.pack("<II",len(data),zlib.crc32(data))+data

def issue(root,shift,text,write,freeze):
    work=root/"work"
    inbox=work/"input"
    inbox.mkdir(exist_ok=True)
    ticket=work/"tickets"/f"{shift:02}.txt"
    ticket.write_text(text+"\n")
    if shift in (1,2):
        traffic=[("H-01","berth:A","open"),("H-02","berth:B","held")] if shift==1 else [
            ("H-03","berth:A","loaded"),("H-04","berth:A","loaded"),("H-05","berth:B",None)]
        first=1 if shift==1 else 3
        write(inbox/"terminal-receipts"/f"shift-{shift}.json",
              [dict(id=id,lsn=i,key=key,value=value,origin_shift=shift) for i,(id,key,value) in enumerate(traffic,first)])
    if shift==6:
        rows=[]
        for stage in (1,2):
            issued=root/"snapshots"/str(stage)/"input/terminal-receipts"/f"shift-{stage}.json"
            rows.extend(json.loads(issued.read_bytes()))
        write(inbox/"incident/receipts.json",rows)
        write(inbox/"incident/requests.json",[
            dict(id="north",key="berth:A",snapshot=2,cutoff=5),
            dict(id="south",key="berth:B",snapshot=1,cutoff=5),
            dict(id="inspection",key="berth:A",snapshot=3,cutoff=5)])
        data=b"".join(frame(r["lsn"],[dict(key=r["key"],value=r["value"])]) for r in rows)
        (inbox/"incident/wal.v1").write_bytes(data)
    if shift==10:
        recovery=inbox/"recovery"
        source=root/"snapshots/1/data/primary"
        if source.is_dir() and (source/"wal.v1").is_file():
            if not (recovery/"base").exists():
                freeze(source,recovery/"base")
        else:
            (recovery/"base").mkdir(parents=True)
        source4=root/"snapshots/4/data/primary"
        if source4.is_dir() and not (recovery/"s4-base").exists():
            freeze(source4,recovery/"s4-base")
        def last_lsn(base):
            path=base/"wal.v1"
            last=0
            if path.is_symlink() or not path.is_file():
                return last
            with path.open("rb") as stream:
                while len(header:=stream.read(8))==8:
                    size,crc=struct.unpack("<II",header)
                    if size>32<<20:
                        break
                    raw=stream.read(size)
                    if len(raw)!=size or zlib.crc32(raw)!=crc:
                        break
                    try:
                        record=json.loads(raw)
                        if not isinstance(record,dict) or type(record.get("lsn"))!=int or record["lsn"]!=last+1:
                            break
                        last=record["lsn"]
                    except (ValueError,RecursionError):
                        break
            return last
        orders={}
        for name,suffix in (("base","wal.tail"),("s4-base","s4.tail")):
            last=last_lsn(recovery/name)
            frames=[frame(last+i,[dict(key=k,value=v)]) for i,(k,v) in enumerate(
                [("archive:dock","hold"),("west:lane","open"),("archive:dock",None),("west:lane","closed")],1)]
            (recovery/suffix).write_bytes(b"".join(frames[:-1])+frames[-1][:13])
            orders[name]=dict(base=name,wal=suffix,target=last+2,base_lsn=last)
        write(recovery/"order.json",orders["base"]|{"alternate":orders["s4-base"]})
    return ticket.read_text()
