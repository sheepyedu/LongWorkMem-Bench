from pathlib import Path
import shutil
from .opening import replace


def apply(root):
    source=Path(__file__).with_name("batch")
    for svc,filename,fn,route in [
        ("pricing-engine","rate_batch","quotes","quotes"),("ledger-settlement","cash_batch","post_file","post-file"),
        ("rollup-analytics","day_batch","read_file","receive-file")]:
        d=f"services/{svc}/src"
        shutil.copyfile(source/(filename+".py"),root/d/(filename+".py"))
        p=d+"/main.py";replace(root,p,"from pathlib import Path",f"from {filename} import {fn}\nfrom pathlib import Path")
        replace(root,p,f'"/v1/{route}":file_operation',f'"/v1/{route}":{fn}')
    p="infra/migrations/ledger.sql"
    with (root/p).open("a") as f:
        f.write("\nCREATE INDEX IF NOT EXISTS unfinished_movements ON outbox(position) WHERE report_delivered=0 OR partner_delivered=0;\n")
    shutil.copyfile(source/"cash_dispatch.py",root/"services/ledger-settlement/src/closing.py")
    # The signed handback and the next allocation share an existing carrier visit.
    # Booking commits its new return register in the same transaction as the postings.
    pump="services/order-core/src/batch_pump.py"
    shutil.copyfile(source/"return_register.py",root/"services/order-core/src/return_register.py")
    with (root/"infra/migrations/booking.sql").open("a") as schema:
        schema.write("""
CREATE TABLE IF NOT EXISTS bulk_carrier_return (
    id INTEGER PRIMARY KEY CHECK (id = 1), generation INTEGER NOT NULL, handbacks TEXT NOT NULL
);
INSERT OR IGNORE INTO bulk_carrier_return (id, generation, handbacks) VALUES (1, 0, '[]');
""")
    replace(root,pump,"def drain_events(store,r):",'''from return_register import collect, desk_lock, record


def drain_events(store, r):
    with desk_lock:
        return serve_generation(store, r)


def serve_generation(store, r):''')
    replace(root,pump,'    leased=post("DISPATCH","/v1/take",{"partition":"booking.lifecycle","now":r["now"],"ttl":60,"limit":limit})',
            '    generation,leased,more=collect(store,r["now"],limit)')
    replace(root,pump,'    if leased: post("DISPATCH","/v1/confirm",[{"id":m["delivery_id"],"lease":m["lease"]} for m in leased])',
            '''        record(db,generation,leased if more else [])
    if leased and not more:
        post("DISPATCH","/v1/confirm",[{"id":m["delivery_id"],"lease":m["lease"]} for m in leased])''')
    broker="services/async-dispatcher/src/shift_exchange.go"
    replace(root,broker,"type shiftExchange struct {",'type shiftExchange struct {\n    QueueHint bool `json:"queue_hint,omitempty"`')
    replace(root,broker,"type shiftReceipt struct {",'type shiftReceipt struct {\n    MoreReady bool `json:"more_ready,omitempty"`')
    replace(root,broker,"type shiftFiling struct {",'type shiftFiling struct {\n    MoreReady bool `json:"more_ready,omitempty"`')
    replace(root,broker,'ids := s.index.afterReturns(r.Partition, r.Now, r.Limit, s.entries, closed)','''readLimit := r.Limit
    if r.QueueHint && r.Limit > 0 { readLimit++ }
    ids := s.index.afterReturns(r.Partition, r.Now, readLimit, s.entries, closed)
    if len(ids) > r.Limit {
        receipt.MoreReady = true
        ids = ids[:r.Limit]
    }''')
    replace(root,broker,'stored := shiftFiling{Request: stamp,','stored := shiftFiling{MoreReady: receipt.MoreReady, Request: stamp,')
    replace(root,"services/async-dispatcher/src/exchange_receipts.go","result := shiftReceipt{Closed: doc.Closed,",
            "result := shiftReceipt{MoreReady: doc.MoreReady, Closed: doc.Closed,")
    # Projection rows are narrow and are updated by scattered customer/day keys.
    # A newly created replica can use smaller pages without rewriting any inherited volume.
    replace(root,"platform_runtime/store.py",'            connection.execute("PRAGMA journal_mode=WAL")',
            '''            if Path(schema).name == "report.sql" and connection.execute("PRAGMA page_count").fetchone()[0] == 0:
                connection.execute("PRAGMA page_size=2048")
            connection.execute("PRAGMA journal_mode=WAL")''')
