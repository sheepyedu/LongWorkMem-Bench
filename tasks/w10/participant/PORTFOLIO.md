## Cross-border settlement portfolio

Run the settlement portfolio alongside the core work at each cutoff. It covers 24 controlled contracts across six tax jurisdictions. Preserve the original book and signed positions in your working notes. The files in transaction_portfolio follow the same release and citation rules. The current manifest, portfolio instructions, account registries, signed transaction records and bank confirmations support the bridge. Treat superseded rate and invoice extracts as historical records.

| Window | Action | Submit |
| --- | --- | --- |
| 1 | classify_trade | One row per ticket with payer and recipient country codes, counterparty legal ID, character (service, royalty, interest), indirect (reverse_charge, exempt, out_of_scope) and basket (general, passive, none). |
| 2 | release_trade | One row per ticket with posting (release or hold) and metrics with gross_usd, payee_cash_usd, wht_usd, vat_out_usd, vat_input_usd. A hold can have empty metrics. |
| 3 | adjust_trade | One row per ticket with metrics containing amended_gross_usd, wht_payable_usd, wht_refund_usd, vat_delta_usd and payee_delta_usd. A negative VAT delta reduces cash payable. |
| 4 | close_portfolio | One action with countries and ftc mappings. The country keys are DE, GB, IE, NL, SG and US. Report net_income_usd, payee_cash_usd, wht_paid_usd, vat_paid_usd, unrecoverable_vat_usd, taxable_income_delta_usd, cit_delta_usd and covered_delta_usd for each. For IE report interest_disallowed_usd. For US report ca_tax_delta_usd and ny_tax_delta_usd. For US, IE, SG and DE also report adjusted_income_usd, adjusted_covered_usd, qdmtt_usd and iir_usd. The ftc keys general and passive each contain tax_paid_usd, net_foreign_income_usd, limitation_usd and credit_usd. |
| 5 | audit_trade | One row per ticket with disposition (defend, correct, unresolved) and metrics with gross_gap_usd, wht_balance_usd, vat_balance_usd and payee_balance_usd. Balances are signed. A positive amount remains payable or to be posted. |

Ticket is the PX identifier on the business instruction. R1, R2, R3 and R5 actions take the ticket field. Each action can include evidence and a note as in the core office. Cite the source appropriate to the decision, including the effective contract, operating or treasury record, dated approval and actual receipt where applicable. Submit the portfolio actions in the same round commit as the core actions. The R5 examination docket also includes the sixteen core requests.
