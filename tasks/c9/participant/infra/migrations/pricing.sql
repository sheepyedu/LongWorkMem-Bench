CREATE TABLE IF NOT EXISTS tariff(
  band TEXT NOT NULL, unit_code TEXT NOT NULL, valid_from INTEGER NOT NULL,
  rate_bps INTEGER NOT NULL CHECK(rate_bps BETWEEN 0 AND 10000),
  fx_num INTEGER NOT NULL CHECK(fx_num>0), fx_den INTEGER NOT NULL CHECK(fx_den>0),
  authority TEXT NOT NULL, PRIMARY KEY(band,unit_code,valid_from));
INSERT OR IGNORE INTO tariff VALUES
('retail','EUR',0,180,1,1,'T-113'),('retail','EUR',86400,220,1,1,'T-155'),
('retail','USD',0,165,9307,10000,'T-113'),('retail','USD',86400,205,9311,10000,'T-155'),
('enterprise','EUR',0,75,1,1,'T-113'),('enterprise','EUR',86400,95,1,1,'T-155'),
('enterprise','USD',0,65,9307,10000,'T-113'),('enterprise','USD',86400,85,9311,10000,'T-155');
INSERT OR IGNORE INTO tariff VALUES
('retail','EUR',172800,260,1,1,'T-162'),('retail','USD',172800,240,9311,10000,'T-162'),
('enterprise','EUR',172800,110,1,1,'T-162'),('enterprise','USD',172800,100,9311,10000,'T-162');

CREATE TABLE IF NOT EXISTS rate_circular(
  number TEXT NOT NULL, revision INTEGER NOT NULL, checksum TEXT NOT NULL,
  document TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN ('open','superseded','published')),
  PRIMARY KEY(number,revision)
);
CREATE TABLE IF NOT EXISTS circular_endorsement(
  number TEXT NOT NULL, revision INTEGER NOT NULL, desk TEXT NOT NULL,
  signer TEXT NOT NULL, at INTEGER NOT NULL,
  PRIMARY KEY(number,revision,desk), UNIQUE(number,revision,signer),
  FOREIGN KEY(number,revision) REFERENCES rate_circular(number,revision)
);
CREATE TABLE IF NOT EXISTS forward_offer(
    dealer TEXT NOT NULL,number TEXT NOT NULL,revision INTEGER NOT NULL,predecessor TEXT REFERENCES forward_offer(seal),
    seal TEXT NOT NULL UNIQUE,document TEXT NOT NULL,closed_at INTEGER,close_instruction TEXT,
    PRIMARY KEY(dealer,number,revision), CHECK((closed_at IS NULL)=(close_instruction IS NULL))
);
CREATE TABLE IF NOT EXISTS forward_ticket(
    ticket TEXT PRIMARY KEY,offer_seal TEXT NOT NULL REFERENCES forward_offer(seal),merchant TEXT NOT NULL,
    sequence INTEGER NOT NULL,committed_at INTEGER NOT NULL,units INTEGER NOT NULL CHECK(units>0),
    identity TEXT NOT NULL,receipt TEXT NOT NULL,UNIQUE(merchant,sequence)
);
CREATE INDEX IF NOT EXISTS forward_ticket_by_offer ON forward_ticket(offer_seal);
CREATE TABLE IF NOT EXISTS venue_print(
    ordinal INTEGER PRIMARY KEY,dealer TEXT NOT NULL,instrument TEXT NOT NULL,sequence INTEGER NOT NULL,
    observed INTEGER NOT NULL,received INTEGER NOT NULL,digest TEXT NOT NULL,body TEXT NOT NULL,
    UNIQUE(dealer,instrument,sequence)
);
CREATE INDEX IF NOT EXISTS venue_tape_cut ON venue_print(instrument,observed,received,ordinal);
CREATE TABLE IF NOT EXISTS venue_fixing(name TEXT PRIMARY KEY,seal TEXT NOT NULL UNIQUE,receipt TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS fixing_dealer(
    name TEXT NOT NULL REFERENCES venue_fixing(name),ordinal INTEGER NOT NULL,body TEXT NOT NULL,PRIMARY KEY(name,ordinal)
);

CREATE TABLE IF NOT EXISTS sheet_term (
    serial INTEGER PRIMARY KEY, band TEXT NOT NULL, currency TEXT NOT NULL,
    effective INTEGER NOT NULL, basis_points INTEGER NOT NULL, numerator INTEGER NOT NULL,
    denominator INTEGER NOT NULL, authority TEXT NOT NULL, UNIQUE(band,currency,effective)
);
CREATE INDEX IF NOT EXISTS sheet_term_scope ON sheet_term(band,currency,effective,serial);
CREATE TRIGGER IF NOT EXISTS record_sheet_term AFTER INSERT ON tariff BEGIN
    INSERT INTO sheet_term(band,currency,effective,basis_points,numerator,denominator,authority)
    VALUES(NEW.band,NEW.unit_code,NEW.valid_from,NEW.rate_bps,NEW.fx_num,NEW.fx_den,NEW.authority);
END;
INSERT OR IGNORE INTO sheet_term(band,currency,effective,basis_points,numerator,denominator,authority)
SELECT band,unit_code,valid_from,rate_bps,fx_num,fx_den,authority FROM tariff
WHERE NOT EXISTS (SELECT 1 FROM sheet_term t WHERE t.band=tariff.band AND t.currency=tariff.unit_code AND t.effective=tariff.valid_from)
ORDER BY valid_from,band,unit_code;
CREATE TABLE IF NOT EXISTS price_sheet (
    folio TEXT PRIMARY KEY, desk TEXT NOT NULL, predecessor TEXT REFERENCES price_sheet(seal),
    specification TEXT NOT NULL, through_serial INTEGER NOT NULL, seal TEXT NOT NULL UNIQUE, cover TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS one_price_sheet_successor ON price_sheet(desk,coalesce(predecessor,''));

CREATE TABLE IF NOT EXISTS allowance_agreement(
    programme TEXT NOT NULL, edition INTEGER NOT NULL, since INTEGER NOT NULL,
    denomination TEXT NOT NULL, signature TEXT UNIQUE NOT NULL, terms TEXT NOT NULL,
    PRIMARY KEY(programme,edition), UNIQUE(programme,since)
);
CREATE TABLE IF NOT EXISTS allowance_account(
    programme TEXT NOT NULL, owner TEXT NOT NULL, turnover INTEGER NOT NULL,
    allowance INTEGER NOT NULL, PRIMARY KEY(programme,owner)
);
CREATE TABLE IF NOT EXISTS allowance_lot(
    programme TEXT NOT NULL,owner TEXT NOT NULL,lot TEXT NOT NULL,body TEXT NOT NULL,
    returned INTEGER NOT NULL, withdrawn INTEGER NOT NULL, PRIMARY KEY(programme,owner,lot)
);
CREATE TABLE IF NOT EXISTS allowance_entry(
    filing INTEGER PRIMARY KEY, operation TEXT NOT NULL UNIQUE, programme TEXT NOT NULL,
    owner TEXT NOT NULL, lot TEXT NOT NULL, event INTEGER NOT NULL, kind TEXT NOT NULL,
    request TEXT NOT NULL, signature TEXT NOT NULL UNIQUE, reply TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS allowance_chronology ON allowance_entry(programme,owner,event,filing);
CREATE TABLE IF NOT EXISTS allowance_close(statement TEXT PRIMARY KEY,scope TEXT NOT NULL,receipt TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS allowance_leaf(
    statement TEXT NOT NULL REFERENCES allowance_close(statement), ordinal INTEGER NOT NULL,
    filing INTEGER NOT NULL REFERENCES allowance_entry(filing),signature TEXT NOT NULL,
    PRIMARY KEY(statement,ordinal),UNIQUE(statement,filing)
);
