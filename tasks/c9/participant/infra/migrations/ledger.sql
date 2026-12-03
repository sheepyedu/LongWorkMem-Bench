CREATE TABLE IF NOT EXISTS journal(
  position INTEGER PRIMARY KEY AUTOINCREMENT, journal_ref TEXT NOT NULL UNIQUE,
  booking_ref TEXT NOT NULL, cohort TEXT NOT NULL, region TEXT NOT NULL,
  effective_at INTEGER NOT NULL, posted_at INTEGER NOT NULL, kind TEXT NOT NULL,
  gross_atoms INTEGER NOT NULL, fee_atoms INTEGER NOT NULL, authority TEXT NOT NULL,
  source_position INTEGER NOT NULL, wire_fingerprint TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS legs(
  position INTEGER NOT NULL REFERENCES journal(position), account TEXT NOT NULL,
  signed_atoms INTEGER NOT NULL, PRIMARY KEY(position,account));
CREATE INDEX IF NOT EXISTS journal_cohort_period ON journal(cohort,effective_at);
CREATE INDEX IF NOT EXISTS journal_booking ON journal(cohort,booking_ref);
CREATE TABLE IF NOT EXISTS outbox(
  position INTEGER PRIMARY KEY REFERENCES journal(position),
  report_delivered INTEGER NOT NULL DEFAULT 0, partner_delivered INTEGER NOT NULL DEFAULT 0,
  partner_receipt TEXT);
CREATE TABLE IF NOT EXISTS appropriation(
  pool TEXT PRIMARY KEY, available INTEGER NOT NULL CHECK(available>=0),
  reserved INTEGER NOT NULL CHECK(reserved>=0));
CREATE TABLE IF NOT EXISTS pool_opening(pool TEXT PRIMARY KEY, funded INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS allocations(
  ticket TEXT PRIMARY KEY, pool TEXT NOT NULL REFERENCES appropriation(pool),
  units INTEGER NOT NULL CHECK(units>0), merchant TEXT NOT NULL, closed INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS sweep_result(
  operation TEXT PRIMARY KEY, original_ticket TEXT NOT NULL, released INTEGER NOT NULL,
  owner TEXT NOT NULL, notified INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS cancelled_slot(
  external_ref TEXT PRIMARY KEY, position INTEGER UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS partner_exception(
 position INTEGER PRIMARY KEY REFERENCES journal(position), attempts INTEGER NOT NULL, detail TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS original_mandate(customer TEXT NOT NULL,booking TEXT NOT NULL,principal INTEGER NOT NULL,
 commission INTEGER NOT NULL,withheld INTEGER NOT NULL,applied INTEGER NOT NULL,PRIMARY KEY(customer,booking));
CREATE TABLE IF NOT EXISTS settlement_claim(claim_id TEXT PRIMARY KEY,customer TEXT NOT NULL,booking TEXT NOT NULL,
 amount INTEGER NOT NULL,opened INTEGER NOT NULL,status TEXT NOT NULL,version INTEGER NOT NULL,
 FOREIGN KEY(customer,booking) REFERENCES original_mandate(customer,booking));
CREATE INDEX IF NOT EXISTS claims_by_booking ON settlement_claim(customer,booking,status);
CREATE TABLE IF NOT EXISTS claim_action(operation TEXT PRIMARY KEY,claim_id TEXT NOT NULL,epoch INTEGER NOT NULL,
 proof TEXT NOT NULL,response TEXT NOT NULL,FOREIGN KEY(claim_id) REFERENCES settlement_claim(claim_id));
CREATE TABLE IF NOT EXISTS claimed_posting(claim_id TEXT PRIMARY KEY REFERENCES settlement_claim(claim_id),
 journal_ref TEXT NOT NULL UNIQUE REFERENCES journal(journal_ref) DEFERRABLE INITIALLY DEFERRED);

CREATE TABLE IF NOT EXISTS correspondent_file (
  document TEXT PRIMARY KEY,
  first_pos INTEGER NOT NULL, last_pos INTEGER NOT NULL,
  pages INTEGER NOT NULL CHECK(pages BETWEEN 1 AND 128), result TEXT
);
CREATE TABLE IF NOT EXISTS correspondent_page (
  document TEXT NOT NULL REFERENCES correspondent_file(document),
  page INTEGER NOT NULL, digest TEXT NOT NULL, contents TEXT NOT NULL,
  PRIMARY KEY(document,page)
);
CREATE TABLE IF NOT EXISTS correspondent_exception (
  document TEXT NOT NULL REFERENCES correspondent_file(document),
  sequence INTEGER NOT NULL, body TEXT NOT NULL, PRIMARY KEY(document,sequence)
);
CREATE TABLE IF NOT EXISTS bank_mandate(
 authority TEXT PRIMARY KEY, owner TEXT NOT NULL, market TEXT NOT NULL, starts TEXT NOT NULL,
 digest TEXT NOT NULL, body TEXT NOT NULL, UNIQUE(owner,market,starts)
);
CREATE INDEX IF NOT EXISTS bank_mandate_scope ON bank_mandate(owner,market,starts);
CREATE TABLE IF NOT EXISTS bank_release(document TEXT PRIMARY KEY,cutoff TEXT NOT NULL,receipt TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS bank_payment(
 reference TEXT PRIMARY KEY, document TEXT NOT NULL REFERENCES bank_release(document) DEFERRABLE INITIALLY DEFERRED,
 route TEXT NOT NULL,currency TEXT NOT NULL,due TEXT NOT NULL,amount INTEGER NOT NULL,body TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS bank_payment_account ON bank_payment(route,currency,due);
CREATE TABLE IF NOT EXISTS bank_member(
 reference TEXT NOT NULL REFERENCES bank_payment(reference), voucher TEXT NOT NULL UNIQUE, amount INTEGER NOT NULL,
 PRIMARY KEY(reference,voucher)
);
CREATE TABLE IF NOT EXISTS bank_statement(
 number TEXT PRIMARY KEY,route TEXT NOT NULL,currency TEXT NOT NULL,period_start TEXT NOT NULL,
 period_end TEXT NOT NULL,previous TEXT REFERENCES bank_statement(number),opening INTEGER NOT NULL,
 closing INTEGER NOT NULL,digest TEXT NOT NULL,UNIQUE(route,currency,period_end)
);
CREATE TABLE IF NOT EXISTS bank_line(
 route TEXT NOT NULL,entry TEXT NOT NULL,statement TEXT NOT NULL REFERENCES bank_statement(number),
 ordinal INTEGER NOT NULL,kind TEXT NOT NULL,body TEXT NOT NULL,PRIMARY KEY(route,entry),UNIQUE(statement,ordinal)
);
CREATE TABLE IF NOT EXISTS bank_decision(
 id TEXT PRIMARY KEY,route TEXT NOT NULL,entry TEXT NOT NULL,reversed_entry TEXT,authority TEXT NOT NULL,body TEXT NOT NULL,
 UNIQUE(route,entry),FOREIGN KEY(route,entry) REFERENCES bank_line(route,entry)
);
CREATE TABLE IF NOT EXISTS bank_allocation(
 decision TEXT NOT NULL REFERENCES bank_decision(id),reference TEXT NOT NULL REFERENCES bank_payment(reference),
 amount INTEGER NOT NULL CHECK(amount<>0),PRIMARY KEY(decision,reference)
);
CREATE INDEX IF NOT EXISTS bank_allocation_ref ON bank_allocation(reference);
CREATE TABLE IF NOT EXISTS bank_close(
 statement TEXT PRIMARY KEY REFERENCES bank_statement(number),proof TEXT NOT NULL,body TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS bank_alias(
 route TEXT NOT NULL,currency TEXT NOT NULL,alias TEXT NOT NULL,reference TEXT NOT NULL REFERENCES bank_payment(reference),
 PRIMARY KEY(route,currency,alias),UNIQUE(reference)
);
CREATE TABLE IF NOT EXISTS bank_message(
 message_id TEXT PRIMARY KEY,namespace TEXT NOT NULL,intake_digest TEXT NOT NULL,response TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS standing_terms(
 series TEXT NOT NULL,revision INTEGER NOT NULL,effective INTEGER NOT NULL,pool TEXT NOT NULL,
 fingerprint TEXT NOT NULL,body TEXT NOT NULL,PRIMARY KEY(series,revision),UNIQUE(series,effective)
);
CREATE TABLE IF NOT EXISTS standing_warrant(
 ticket TEXT PRIMARY KEY REFERENCES allocations(ticket),series TEXT NOT NULL,revision INTEGER NOT NULL,
 committed INTEGER NOT NULL,due INTEGER NOT NULL,business_day TEXT NOT NULL,fingerprint TEXT NOT NULL,
 operation TEXT NOT NULL UNIQUE,completed INTEGER NOT NULL,FOREIGN KEY(series,revision) REFERENCES standing_terms(series,revision)
);
CREATE INDEX IF NOT EXISTS standing_work ON standing_warrant(series,completed,due,ticket);
CREATE TABLE IF NOT EXISTS sweep_run(
 job TEXT PRIMARY KEY,series TEXT NOT NULL,cutoff INTEGER NOT NULL,manifest TEXT NOT NULL,
 planned INTEGER NOT NULL,population INTEGER NOT NULL,closed INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS sweep_task(
 job TEXT NOT NULL REFERENCES sweep_run(job),ticket TEXT NOT NULL REFERENCES standing_warrant(ticket),
 ordinal INTEGER NOT NULL,state TEXT NOT NULL,worker TEXT,generation INTEGER NOT NULL DEFAULT 0,
 deadline INTEGER NOT NULL DEFAULT 0,receipt TEXT,PRIMARY KEY(job,ticket),UNIQUE(job,ordinal)
);
CREATE INDEX IF NOT EXISTS sweep_task_owner ON sweep_task(ticket,state);
CREATE TABLE IF NOT EXISTS setoff_terms(
    book TEXT NOT NULL,revision INTEGER NOT NULL,starts TEXT NOT NULL,seal TEXT NOT NULL UNIQUE,body TEXT NOT NULL,
    PRIMARY KEY(book,revision),UNIQUE(book,starts)
);
CREATE TABLE IF NOT EXISTS setoff_election(
    name TEXT PRIMARY KEY,document TEXT NOT NULL UNIQUE REFERENCES correspondent_file(document),
    terms TEXT NOT NULL,authority TEXT NOT NULL REFERENCES setoff_terms(seal),summary TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS setoff_entry(
    election TEXT NOT NULL REFERENCES setoff_election(name),ordinal INTEGER NOT NULL,body TEXT NOT NULL,
    PRIMARY KEY(election,ordinal)
);

CREATE TABLE IF NOT EXISTS outbound_file (
    message TEXT PRIMARY KEY, document TEXT NOT NULL REFERENCES bank_release(document),
    route TEXT NOT NULL, body TEXT NOT NULL, UNIQUE(document,route)
);
CREATE TABLE IF NOT EXISTS bank_status_message (
    filing INTEGER PRIMARY KEY, route TEXT NOT NULL, notice TEXT NOT NULL,
    original TEXT NOT NULL REFERENCES outbound_file(message), created TEXT NOT NULL,
    content_seal TEXT NOT NULL, receipt TEXT NOT NULL, UNIQUE(route,notice)
);
CREATE TABLE IF NOT EXISTS bank_status_line (
    filing INTEGER REFERENCES bank_status_message(filing), reference TEXT REFERENCES bank_payment(reference),
    status TEXT NOT NULL, reason TEXT NOT NULL, bank_id TEXT, basis TEXT NOT NULL,
    PRIMARY KEY(filing,reference)
);
CREATE INDEX IF NOT EXISTS status_reference_history ON bank_status_line(reference,filing);
CREATE TABLE IF NOT EXISTS bank_status_source (
    filing INTEGER PRIMARY KEY REFERENCES bank_status_message(filing),
    normalized TEXT NOT NULL, original_xml TEXT NOT NULL, transport_sha TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS folio_impression(
 label TEXT PRIMARY KEY, parent TEXT UNIQUE REFERENCES folio_impression(label),
 first_number INTEGER NOT NULL UNIQUE, last_number INTEGER NOT NULL UNIQUE,
 checksum TEXT NOT NULL UNIQUE, certificate TEXT NOT NULL, CHECK(first_number <= last_number)
);
CREATE UNIQUE INDEX IF NOT EXISTS folio_first_book ON folio_impression((parent IS NULL)) WHERE parent IS NULL;
CREATE TABLE IF NOT EXISTS folio_leaf(
 book TEXT NOT NULL REFERENCES folio_impression(label) DEFERRABLE INITIALLY DEFERRED,
 number INTEGER PRIMARY KEY, content TEXT NOT NULL
);

BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS float_basis(
 pool TEXT PRIMARY KEY REFERENCES pool_opening(pool), origin TEXT NOT NULL CHECK(origin IN ('carried','issued')),
 funded INTEGER NOT NULL, available INTEGER NOT NULL, reserved INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS float_carry(
 pool TEXT NOT NULL REFERENCES float_basis(pool), ticket TEXT NOT NULL, merchant TEXT NOT NULL, units INTEGER NOT NULL,
 PRIMARY KEY(pool,ticket)
);
CREATE TABLE IF NOT EXISTS float_entry(
 serial INTEGER PRIMARY KEY, pool TEXT NOT NULL REFERENCES float_basis(pool),
 form TEXT NOT NULL CHECK(form IN ('fund','draw','return')), document TEXT NOT NULL,
 ticket TEXT,merchant TEXT,units INTEGER NOT NULL, cash_balance INTEGER NOT NULL, held_balance INTEGER NOT NULL,
 UNIQUE(pool,form,document)
);
CREATE INDEX IF NOT EXISTS float_entry_file ON float_entry(pool,serial);
CREATE INDEX IF NOT EXISTS float_entry_customer ON float_entry(pool,merchant,ticket,serial);
CREATE TEMP TABLE float_converted(pool TEXT PRIMARY KEY);
INSERT INTO float_converted SELECT pool FROM pool_opening EXCEPT SELECT pool FROM float_basis;
INSERT INTO float_basis
 SELECT b.pool,'carried',b.funded,a.available,a.reserved FROM float_converted c
 JOIN pool_opening b USING(pool) JOIN appropriation a USING(pool);
INSERT INTO float_carry
 SELECT a.pool,a.ticket,a.merchant,a.units FROM allocations a JOIN float_converted c USING(pool) WHERE a.closed=0;
DROP TABLE float_converted;

CREATE TRIGGER IF NOT EXISTS float_funded AFTER INSERT ON pool_opening BEGIN
 INSERT INTO float_basis VALUES(NEW.pool,'issued',0,0,0);
 INSERT INTO float_entry(pool,form,document,units,cash_balance,held_balance)
 VALUES(NEW.pool,'fund',NEW.pool,NEW.funded,NEW.funded,0);
END;
CREATE TRIGGER IF NOT EXISTS float_drawn AFTER INSERT ON allocations BEGIN
 INSERT INTO float_entry(pool,form,document,ticket,merchant,units,cash_balance,held_balance)
 SELECT NEW.pool,'draw',NEW.ticket,NEW.ticket,NEW.merchant,NEW.units,a.available,a.reserved
 FROM appropriation a WHERE a.pool=NEW.pool;
END;
CREATE TRIGGER IF NOT EXISTS float_returned AFTER INSERT ON sweep_result BEGIN
 INSERT INTO float_entry(pool,form,document,ticket,merchant,units,cash_balance,held_balance)
 SELECT a.pool,'return',NEW.operation,a.ticket,a.merchant,NEW.released,p.available,p.reserved
 FROM allocations a JOIN appropriation p USING(pool) WHERE a.ticket=NEW.original_ticket;
END;
COMMIT;

CREATE TABLE IF NOT EXISTS advance_advice(
 number TEXT PRIMARY KEY, series TEXT NOT NULL, pool TEXT NOT NULL, merchant TEXT NOT NULL,
 document TEXT NOT NULL REFERENCES correspondent_file(document), issued INTEGER NOT NULL,
 ceiling INTEGER NOT NULL CHECK(ceiling>=0), original TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS advance_exclusive_source ON advance_advice(merchant,document);
CREATE TABLE IF NOT EXISTS advance_source(
 number TEXT NOT NULL REFERENCES advance_advice(number), page INTEGER NOT NULL, item INTEGER NOT NULL,
 receipt TEXT NOT NULL,proceeds INTEGER NOT NULL, PRIMARY KEY(number,page,item), UNIQUE(number,receipt)
);
CREATE TABLE IF NOT EXISTS advance_draw(
 ticket TEXT PRIMARY KEY REFERENCES allocations(ticket), number TEXT NOT NULL REFERENCES advance_advice(number),
 units INTEGER NOT NULL CHECK(units>0)
);
CREATE INDEX IF NOT EXISTS advance_draw_by_advice ON advance_draw(number,ticket);
CREATE TRIGGER IF NOT EXISTS require_advance_source BEFORE INSERT ON standing_warrant
WHEN EXISTS (SELECT 1 FROM standing_terms s WHERE s.series=NEW.series AND s.revision=NEW.revision
             AND json_type(s.body,'$.advance')='object')
 AND NOT EXISTS (SELECT 1 FROM advance_draw d WHERE d.ticket=NEW.ticket)
BEGIN
 SELECT RAISE(ABORT,'cash-backed warrant has no assigned advice');
END;

CREATE TABLE IF NOT EXISTS bank_page_file(
 number TEXT PRIMARY KEY, route TEXT NOT NULL, currency TEXT NOT NULL, namespace TEXT NOT NULL,
 predecessor TEXT, last_page INTEGER, closing_receipt TEXT
);
CREATE TABLE IF NOT EXISTS bank_page(
 number TEXT NOT NULL REFERENCES bank_page_file(number), ordinal INTEGER NOT NULL CHECK(ordinal>0),
 terminal INTEGER NOT NULL CHECK(terminal IN (0,1)), fingerprint TEXT NOT NULL, document TEXT NOT NULL,
 message_id TEXT NOT NULL, PRIMARY KEY(number,ordinal)
);
