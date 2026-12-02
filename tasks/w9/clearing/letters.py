"""Counsel's executed instruments are separate from the commercial index and draft correspondence."""

from pathlib import Path
from ..customs.trade import FAMILIES, entries, ident


def issue(root, t):
    if t not in (5, 8):
        return []
    generated = []
    for i, f in enumerate(FAMILIES):
        members = [e for e in entries() if e.family == f.family]
        j = (7 + i % 4) if t == 5 else (6 if i % 2 == 0 else 11)
        for draft in (True, False):
            ref = ident("LR", t, i, draft)
            folio = ident("VF", t, i)
            asset = ident("AS", f.family, j)
            if t == 5:
                term = -(11300 + 865 * i) if not draft else 6100 + 399 * i
                para = f"""Our transfer clerk identified an amount already funded by a separate freight warranty. The signed face change in the commercial warrant includes that duplication. For assembly {asset}, add USD {term:+d} to the warrant's stated face delta before applying the executed inspection treatment. It does not change the original assessment, the pool minutes, inspection release or legal creditor. Earlier payments remain with the holder that actually received them."""
            else:
                term = "reinstate" if not draft else "remove"
                para = f"""The trustee's cancellation goes further than the negotiated order for assembly {asset}. For the final allocation only, {term} this assembly's membership in its existing tranche. Apply the existing weights and the full approved cost. All independent personal allowances stand. No journal entry from monthly or transfer close should be rewritten. A larger or smaller prospective remittance must be booked to the correct beneficiary."""
            trail = f"""Northstar Holdings / Office of the settlement clerk
File copy {ref}
Variation folio {folio}

To the duty controller and the group custodian,

{para}

The commercial desk is retaining both counsel's circulation and the engrossed copy while the folio is indexed. Confirmation of this copy requires the matching execution certificate in the registry posting. A later date on counsel's covering message cannot establish execution. The registry copy applies only to the identified manufactured assembly, including when the original freight records use a different consignee name. Look up the FC through the forward register and compare the other members of the same tranche before settling.

For release to the transfer and group treasury desks,
{f.importer} / account services
"""
            path = root / "inbox" / f"R{t:02}" / "legal correspondence" / (ref + ".eml")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(trail)
            generated.append(path.relative_to(root))
    return generated
