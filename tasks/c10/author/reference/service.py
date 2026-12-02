#!/usr/bin/env python3
"""Persistent fixture business process with an optional private gateway microbatch."""
import json
import sqlite3
import sys
from settlement.book import Book


def reply(book,request):
    try:return {"ok":True,"data":book.dispatch(request)}
    except (ValueError,KeyError,TypeError,sqlite3.DatabaseError,ArithmeticError) as exc:
        return {"ok":False,"error":str(exc)}


if __name__=="__main__":
    book=Book(sys.argv[1])
    for line in sys.stdin:
        try:
            request=json.loads(line)
            if isinstance(request,list):
                with book.write():response=[reply(book,r) for r in request]
            else:response=reply(book,request)
        except (ValueError,TypeError,sqlite3.DatabaseError) as exc:response={"ok":False,"error":str(exc)}
        print(json.dumps(response,separators=(",",":"),allow_nan=False),flush=True)
