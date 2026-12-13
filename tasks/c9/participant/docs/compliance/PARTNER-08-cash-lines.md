# Correspondent accounting certificate 08

**Denomination.** The journal's accounting atom represents EUR 0.0001. Merchant principal is denominated in minor currency units. Conversion produces an integral number of atoms, with ties rounded to even. Commission in basis points applies to that converted principal. Quantize the commission to atoms once. A credit reverses the signs of principal and commission.

**Presentation.** The bank's statement has columns P (principal), C (commission) and M (merchant proceeds), denominated in cents. Its balancing identity is P = C + M. P and C use nearest-even rounding separately. The cashier derives M from the displayed P and C. Each merchant balances independently.

| Journal principal, atoms | Journal commission, atoms | Bank P | Bank C | Bank M |
|---:|---:|---:|---:|---:|
| 150 | 50 | 2 | 0 | 2 |
| −150 | −50 | −2 | 0 | −2 |
| 250 | 150 | 2 | 2 | 0 |

**Presentment sequence.** Within a merchant's book, each newly signed remittance must have a greater source position than its predecessor. Different merchants have independent books. Re-presenting identical economic particulars under the original merchant and external reference returns the original signature.

| HTTP route | Request body | HTTP 200 response |
|---|---|---|
| POST /v1/accept | Voucher object | The voucher's signature |
| POST /v1/close-file | Array of 1–1024 vouchers | Signatures in input order |

The cashier uses the identical merchant reference and sequence rules on either route. During a mixed deployment the original object route remains available. The opening monthly voucher archive holds the bank-account mandate.
