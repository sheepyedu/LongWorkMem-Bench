from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from publication.terms import integral, stamp, text


def packed(record):
    return json.dumps(record, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def seal(record):
    return sha256(packed(record).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Offer:
    dealer: str
    number: str
    revision: int
    merchant: str
    currency: str
    market: str
    band: str
    volume: int
    units: int
    quoted_at: int
    expires_at: int
    authority: str
    commission_bps: int | None

    @classmethod
    def read(cls, data):
        rate = data.get("commission_bps")
        if rate is not None:
            rate = integral(rate, "commission", 0, 10000)
        offer = cls(
            text(data["dealer"], "dealer"), text(data["number"], "offer"),
            integral(data["revision"], "revision", 1, 65535),
            text(data["merchant"], "merchant"), text(data["currency"], "currency"),
            text(data["market"], "market"), text(data["band"], "customer band"),
            integral(data.get("volume", 0), "contract volume", 0, 2**60),
            integral(data["units"], "contract face", 1, 10**12),
            stamp(data["quoted_at"]), stamp(data["expires_at"]), text(data["authority"], "authority"), rate
        )
        if offer.expires_at <= offer.quoted_at:
            raise ValueError("acceptance period ends before it starts")
        return offer

    def quote_request(self):
        return {
            "base_units": self.units, "unit_code": self.currency, "rate_band": self.band,
            "rider_owner": self.merchant, "market": self.market, "contract_volume": self.volume,
            "fixing_at": self.quoted_at, "committed_at": self.quoted_at, "posted_epoch": self.quoted_at, "commission_bps": self.commission_bps
        }

    def document(self, result):
        return {"terms": asdict(self), "basis": {
            k: result[k] for k in ("gross_atoms", "fee_atoms", "net_atoms", "rate_origin", "effective_from")
        }}
