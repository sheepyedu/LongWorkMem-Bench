"""Read physical frames for operator inspection without changing the image."""
import json
import struct
import zlib

def inspect(stream):
    pos=0
    while header:=stream.read(8):
        if len(header)!=8:
            yield dict(offset=pos,status="torn_header")
            return
        length,crc=struct.unpack("<II",header)
        payload=stream.read(length)
        if len(payload)!=length:
            yield dict(offset=pos,status="torn_payload",expected=length,actual=len(payload))
            return
        if crc!=zlib.crc32(payload):
            yield dict(offset=pos,status="crc_mismatch",length=length)
            return
        record=json.loads(payload)
        yield dict(offset=pos,status="valid",length=length,lsn=record["lsn"],writes=len(record["writes"]))
        pos+=8+length
