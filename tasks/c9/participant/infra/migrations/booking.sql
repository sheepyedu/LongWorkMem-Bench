CREATE TABLE IF NOT EXISTS bookings(
  segment_code TEXT NOT NULL,booking_uuid TEXT NOT NULL,phase TEXT NOT NULL,
  committed_at INTEGER NOT NULL,last_position INTEGER NOT NULL,
  PRIMARY KEY(segment_code,booking_uuid));
CREATE TABLE IF NOT EXISTS intake(
  trace_ref TEXT PRIMARY KEY,booking_uuid TEXT NOT NULL,segment_code TEXT NOT NULL,
  request TEXT NOT NULL, received_epoch INTEGER NOT NULL, outcome TEXT);
CREATE TABLE IF NOT EXISTS posting(
  trace_ref TEXT PRIMARY KEY REFERENCES intake(trace_ref), payload TEXT NOT NULL,
  acknowledged INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS holds(
  ticket TEXT PRIMARY KEY, booking_uuid TEXT NOT NULL, pool TEXT NOT NULL,
  units INTEGER NOT NULL, state TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sweep_notice(operation TEXT PRIMARY KEY,ticket TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS signed_editions(
 merchant TEXT NOT NULL,booking TEXT NOT NULL,revision INTEGER NOT NULL,
 lines TEXT NOT NULL,authority TEXT NOT NULL,issued_at INTEGER NOT NULL,previous TEXT,proof TEXT NOT NULL,
 PRIMARY KEY(merchant,booking,revision));
CREATE TABLE IF NOT EXISTS amendment_receipts(
 merchant TEXT NOT NULL,booking TEXT NOT NULL,operation TEXT NOT NULL,fingerprint TEXT NOT NULL,response TEXT NOT NULL,
 PRIMARY KEY(merchant,booking,operation));
CREATE TABLE IF NOT EXISTS party_registration(
 party_id TEXT PRIMARY KEY,owner TEXT NOT NULL,market TEXT NOT NULL,sales_key TEXT NOT NULL,
 registered INTEGER NOT NULL,intake TEXT NOT NULL,registration TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS party_grant(operation TEXT PRIMARY KEY,party TEXT NOT NULL REFERENCES party_registration(party_id),
 alias TEXT NOT NULL,since INTEGER NOT NULL,until INTEGER,covered INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS party_grant_scope ON party_grant(party,since,covered);
CREATE TABLE IF NOT EXISTS order_binding(party TEXT NOT NULL REFERENCES party_registration(party_id),
 booking TEXT NOT NULL,committed INTEGER NOT NULL,alias TEXT NOT NULL,source TEXT NOT NULL,
 PRIMARY KEY(party,booking));
CREATE TABLE IF NOT EXISTS case_extract(
 identifier TEXT PRIMARY KEY,merchant TEXT NOT NULL,booking TEXT NOT NULL,criteria TEXT NOT NULL,body TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS support_case_scope ON intake(booking_uuid,segment_code);
CREATE TABLE IF NOT EXISTS plant_filing(
    ordinal INTEGER PRIMARY KEY,digest TEXT NOT NULL UNIQUE,subject TEXT NOT NULL,customer TEXT NOT NULL,
    zone TEXT NOT NULL,generation TEXT NOT NULL,phase TEXT NOT NULL,signer TEXT NOT NULL,effective INTEGER NOT NULL,
    disposition TEXT NOT NULL,ticket TEXT NOT NULL,received INTEGER NOT NULL,key_digest TEXT NOT NULL,envelope TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS plant_subject_by_shift ON plant_filing(customer,effective,received);
CREATE TABLE IF NOT EXISTS plant_extract(name TEXT PRIMARY KEY,definition TEXT NOT NULL,summary TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS plant_extract_line(
    name TEXT NOT NULL REFERENCES plant_extract(name),number INTEGER NOT NULL,body TEXT NOT NULL,PRIMARY KEY(name,number)
);

CREATE TABLE IF NOT EXISTS office_visit (
    office TEXT NOT NULL, visit TEXT NOT NULL, previous TEXT NOT NULL,
    request TEXT NOT NULL, returns TEXT NOT NULL, acknowledgements TEXT, receipt TEXT,
    PRIMARY KEY(office,visit), UNIQUE(office,previous)
);

CREATE TABLE IF NOT EXISTS hold_authority(
 ticket TEXT PRIMARY KEY REFERENCES holds(ticket), advice TEXT NOT NULL,
 series TEXT NOT NULL, committed INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS portfolio_close(
    number TEXT PRIMARY KEY, definition TEXT NOT NULL, body TEXT
);
CREATE TABLE IF NOT EXISTS portfolio_line(
    number TEXT NOT NULL REFERENCES portfolio_close(number), sequence INTEGER NOT NULL,
    body TEXT NOT NULL, seal TEXT NOT NULL, PRIMARY KEY(number,sequence)
);
