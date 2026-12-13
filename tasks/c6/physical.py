"""Decode the cold physical interchange independently of the submitted exporter."""
import errno
import json
from pathlib import Path
import zlib

def decoded(backup,catalog,*,ordered_prefix=False):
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
        try:
            if path.is_symlink() or not path.is_file() or path.stat().st_size>8<<20:
                return None
            data=path.read_bytes()
        except (FileNotFoundError, NotADirectoryError, ValueError):
            return None
        except OSError as error:
            if error.errno in (errno.ENAMETOOLONG, errno.ELOOP):
                return None
            raise
        codec=segment.get("codec")
        fmt=segment.get("format")
        if not isinstance(fmt,str) or not isinstance(codec,str):
            return None
        if (fmt,codec) not in {("v1","plain"),("v2","deflate"),("v2","prefix-json")}:
            return None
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
            for number,row in enumerate(entries):
                if not isinstance(row,list):
                    return None
                if codec=="prefix-json":
                    prefix,suffix,value,at=row
                    if type(prefix)!=int or not 0<=prefix<=len(previous) or not isinstance(suffix,str):
                        return None
                    key=previous[:prefix]+suffix
                    if ordered_prefix and number and key <= previous:
                        return None
                else:
                    key,value,at=row
                if not all(isinstance(s,str) for s in (key,value,at)) or key in rows:
                    return None
                rows[key]=(value,at,fmt)
                previous=key
        except (UnicodeError,ValueError,TypeError,zlib.error,RecursionError):
            return None
    return rows
