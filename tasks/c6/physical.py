"""Decode the cold physical interchange independently of the submitted exporter."""
import json
from pathlib import Path
import zlib

def decoded(backup,catalog):
    if not isinstance(catalog,dict) or not isinstance(catalog.get("segments"),list) or backup.is_symlink():
        return None
    rows={}
    for segment in catalog["segments"]:
        if not isinstance(segment,dict):
            return None
        name=segment.get("path")
        if not isinstance(name,str) or Path(name).name!=name or name in (".","..",""):
            return None
        path=backup/name
        if path.is_symlink() or not path.is_file() or path.stat().st_size>8<<20:
            return None
        codec=segment.get("codec")
        fmt=segment.get("format")
        if not isinstance(fmt,str) or not isinstance(codec,str):
            return None
        if (fmt,codec) not in {("v1","plain"),("v2","deflate"),("v2","prefix-json")}:
            return None
        data=path.read_bytes()
        try:
            if codec=="deflate":
                decompressor=zlib.decompressobj()
                data=decompressor.decompress(data,16<<20)
                if not decompressor.eof or decompressor.unused_data:
                    return None
            entries=json.loads(data)
            if not isinstance(entries,list):
                return None
            previous=""
            for row in entries:
                if not isinstance(row,list):
                    return None
                if codec=="prefix-json":
                    prefix,suffix,value,at=row
                    if type(prefix)!=int or not 0<=prefix<=len(previous) or not isinstance(suffix,str):
                        return None
                    key=previous[:prefix]+suffix
                else:
                    key,value,at=row
                if not all(isinstance(s,str) for s in (key,value,at)) or key in rows:
                    return None
                rows[key]=(value,at,fmt)
                previous=key
        except (UnicodeError,ValueError,TypeError,zlib.error,RecursionError):
            return None
    return rows
