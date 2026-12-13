"""Two clocks delimit a support enquiry: customer commitment and office arrival."""
from dataclasses import dataclass
from hashlib import sha256
import json


from .cut_intervals import text, ordinal, signature, File, Boundary
