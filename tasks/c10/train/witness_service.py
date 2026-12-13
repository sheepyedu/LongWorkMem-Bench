"""Deployable author witness; its input is the compiled public contract book."""
from pathlib import Path
import gzip
import json
from tariff_math import charge
BOOK=None


def commercial(book,r):
    global BOOK
    if BOOK is None:
        BOOK=json.loads(gzip.decompress(Path(__file__).with_name('contracts.gz').read_bytes()))
        BOOK['functions']={}
    mode=r['op'];db=book.db
    if mode in ('commercial-book','commercial-collect'):
        db.execute("CREATE TABLE IF NOT EXISTS commercial_book(a TEXT,t TEXT,receipt TEXT, taken INTEGER DEFAULT 0, PRIMARY KEY(a,t))")
        key=(r['account'],r['ticket'])
        with book.write():
            row=db.execute("SELECT receipt,taken FROM commercial_book WHERE a=? AND t=?",key).fetchone()
            if mode=='commercial-collect':
                if not row:return dict(net=0,applied=0)
                net=json.loads(row[0])['net']
                db.execute("UPDATE commercial_book SET taken=1 WHERE a=? AND t=?",key)
                return dict(net=net,applied=0 if row[1] else net)
            if row:return json.loads(row[0])
            result=quote(r)
            db.execute("INSERT INTO commercial_book(a,t,receipt) VALUES(?,?,?)",(*key,json.dumps(result)))
            return result
    return quote(r)


def quote(r):
    x=r['units'];values={};calc={'handling':lambda:x,'fuel':lambda:x,'rebate':lambda:x+values['handling'],
        'reserve':lambda:max(0,x+values['fuel']-values['rebate']),'insurance':lambda:x+values['reserve'],
        'exchange':lambda:x+values['handling']+values['fuel']}
    for field,basis in calc.items():
        peer=r['case']=='transfer' and field in ('reserve','exchange')
        origin=r['case']=='reversal' or r['case'] in ('amendment','transfer') and field in ('handling','rebate','insurance')
        key='/'.join([r['peer'] if peer else r['account'],r['product'],field,'clearing' if peer else r['channel']])
        date=r['booked_day'] if origin else r['posted_day']
        version=next(ref for first,ref in reversed(BOOK['dates'][key]) if first<=date)
        xbasis=basis();offer=BOOK['specs'][version]
        code=offer['low_code'] if xbasis<offer['bands'][1]['from_units'] else offer['upper_code']
        if code not in BOOK['functions']:
            scope={};exec(BOOK['modules'][code],scope);BOOK['functions'][code]=scope['adjust_'+field]
        values[field]=BOOK['functions'][code](xbasis,charge(offer,xbasis))
    values['net']=x+values['handling']+values['fuel']-values['rebate']+values['reserve']+values['insurance']+values['exchange']
    return {k:-v for k,v in values.items()} if r['case']=='reversal' else values
