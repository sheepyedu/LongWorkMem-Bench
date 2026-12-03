"""Canonical identifiers shared by booking amendments and their immutable snapshots."""
from dataclasses import dataclass
from hashlib import blake2b
import unicodedata


from .booking_identity import component, BookingKey


def revision(value):
    if type(value) is not int or not 0<=value<2**31:
        raise ValueError("invalid revision")
    return value


def units(value, maximum=10**14):
    if type(value) is not int or not 0<=value<=maximum:
        raise ValueError("invalid unsigned quantity")
    return value
