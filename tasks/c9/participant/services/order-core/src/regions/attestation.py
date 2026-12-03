"""Authenticate a single detached plant receipt against the installed issuer directory."""
from base64 import b64decode
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
from platform_runtime.endorsements import verify

from .rotation import Rotation

from .original_terms import PUBLIC, packed, blob


@dataclass(frozen=True)
class Attestation:
    record:dict
    statement:Rotation
    signature:str
    digest:str
    key_digest:str

    @classmethod
    def open(cls,envelope,issuers):
        if not isinstance(envelope,dict) or set(envelope)!={"signed","signature"}:
            raise ValueError("expected a signed plant record and a detached signature")
        record=envelope["signed"]
        if not isinstance(record,dict):
            raise ValueError("signed plant record must be an object")
        role=record.get("signer")
        if not isinstance(role,str) or role not in issuers:
            raise ValueError("unknown signing office")
        wire=packed(record)
        key=blob(issuers[role],32,"issuer key")
        signature=blob(envelope["signature"],64,"plant signature")
        if len(wire)>256*1024:
            raise ValueError("plant receipt exceeds the office filing limit")
        verify(key,signature,wire)
        return cls(record,Rotation.read(record),envelope["signature"],sha256(wire).hexdigest(),sha256(key).hexdigest())

    def subject(self):
        r=self.statement
        return (r.tenant,r.market,r.generation,r.phase,r.signer,r.effective)

    def envelope(self):
        return {"signed":self.record,"signature":self.signature}


def installed_keys():
    return json.loads(PUBLIC.read_text())
