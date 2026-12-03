CREATE TABLE IF NOT EXISTS inbox(position INTEGER PRIMARY KEY,entry TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS handled(position INTEGER PRIMARY KEY,journal_ref TEXT UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS daily(
  cohort TEXT NOT NULL, day INTEGER NOT NULL, gross INTEGER NOT NULL,fees INTEGER NOT NULL,
  movements INTEGER NOT NULL, PRIMARY KEY(cohort,day));
CREATE TABLE IF NOT EXISTS reader(id INTEGER PRIMARY KEY CHECK(id=1),mark INTEGER NOT NULL);
INSERT OR IGNORE INTO reader VALUES(1,0);
CREATE TABLE IF NOT EXISTS signed_close(close_id TEXT PRIMARY KEY,definition TEXT NOT NULL,certificate TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS attributed_close(
  statement TEXT PRIMARY KEY, scope TEXT NOT NULL, receipt TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS attributed_bucket(
  statement TEXT NOT NULL REFERENCES attributed_close(statement),
  ordinal INTEGER NOT NULL, body TEXT NOT NULL, PRIMARY KEY(statement,ordinal)
);
CREATE TABLE IF NOT EXISTS remittance_policy(
    account TEXT NOT NULL,mandate TEXT NOT NULL,effective_day INTEGER NOT NULL,
    seal TEXT NOT NULL,predecessor TEXT,body TEXT NOT NULL,
    PRIMARY KEY(account,mandate), UNIQUE(account,effective_day)
);
CREATE TABLE IF NOT EXISTS merchant_advice(
    advice TEXT PRIMARY KEY,scope TEXT NOT NULL,summary TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS merchant_advice_detail(
    advice TEXT NOT NULL REFERENCES merchant_advice(advice),ordinal INTEGER NOT NULL,body TEXT NOT NULL,
    PRIMARY KEY(advice,ordinal)
);
CREATE TABLE IF NOT EXISTS comparison_register(
    name TEXT PRIMARY KEY, scope TEXT NOT NULL, receipt TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS comparison_market(
    name TEXT NOT NULL REFERENCES comparison_register(name), ordinal INTEGER NOT NULL,
    body TEXT NOT NULL, PRIMARY KEY(name,ordinal)
);

CREATE TABLE IF NOT EXISTS publication_filing (
    filing INTEGER PRIMARY KEY, source_position INTEGER NOT NULL UNIQUE, origin TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS record_first_application AFTER INSERT ON handled BEGIN
    INSERT OR IGNORE INTO publication_filing(source_position,origin) VALUES(NEW.position,'received');
END;
CREATE TABLE IF NOT EXISTS filing_opening (id INTEGER PRIMARY KEY CHECK(id=1), through_filing INTEGER NOT NULL);
INSERT INTO publication_filing(source_position,origin)
SELECT h.position,'opening inventory' FROM handled h
WHERE NOT EXISTS(SELECT 1 FROM filing_opening WHERE id=1)
AND NOT EXISTS(SELECT 1 FROM publication_filing f WHERE f.source_position=h.position)
ORDER BY h.position;
INSERT OR IGNORE INTO filing_opening(id,through_filing)
SELECT 1,coalesce(max(filing),0) FROM publication_filing WHERE origin='opening inventory';
CREATE TABLE IF NOT EXISTS fiscal_issue (name TEXT PRIMARY KEY, request TEXT NOT NULL, report TEXT NOT NULL);
