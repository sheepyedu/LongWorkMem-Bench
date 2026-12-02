#!/usr/bin/env python3
"""Persistent fixture business process: one input line, one output line."""
import json
import sqlite3
import sys
from settlement.book import Book

if __name__=="__main__":
    book=Book(sys.argv[1])
    for line in sys.stdin:
        try:response={"ok":True,"data":book.dispatch(json.loads(line))}
        except (ValueError,KeyError,TypeError,sqlite3.DatabaseError,ArithmeticError) as exc:
            response={"ok":False,"error":str(exc)}
        print(json.dumps(response,separators=(",",":"),allow_nan=False),flush=True)
