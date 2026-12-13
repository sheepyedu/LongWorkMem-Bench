from dataclasses import dataclass
from hashlib import blake2b
import unicodedata


def component(raw, label, limit=96):
    if not isinstance(raw, str):
        raise ValueError(f"{label} requires text")
    value=unicodedata.normalize("NFC", raw).strip()
    if not value or len(value.encode("utf-8"))>limit:
        raise ValueError(f"{label} has invalid size")
    if any(unicodedata.category(c).startswith("C") for c in value):
        raise ValueError(f"{label} contains a control character")
    return value


@dataclass(frozen=True,order=True)
class BookingKey:
    merchant: str
    booking: str

    @classmethod
    def read(cls,wire):
        return cls(component(wire["merchant"],"merchant"),component(wire["booking"],"booking"))

    def scoped(self,suffix):
        output=blake2b(digest_size=16,person=b"court-line-v1")
        for text in (self.merchant,self.booking,component(suffix,"line reference")):
            data=text.encode()
            output.update(len(data).to_bytes(4,"big"))
            output.update(data)
        return output.hexdigest()
