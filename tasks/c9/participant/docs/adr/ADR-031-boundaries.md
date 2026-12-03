# ADR 031 · Daybook clock register

The origin is midnight UTC on operating day 0. An epoch is measured in whole seconds. For reporting, the day number is floor(epoch / 86,400); day 29 ends at the opening of day 30. Every period is closed at the left and open at the right. Wall clocks measure service latency. The customer's admission epoch determines the price and the accounting date.

| Merchant epoch | Dated authority | Reader's note |
|---|---|---|
| [0, 86,400) | T-113 | Original conditions |
| [86,400, 172,800) | T-155 | Replaces T-113 from its effective epoch |
| [172,800, next ratified amendment) | T-162 | Retail EUR/USD 260/240 bp; enterprise EUR/USD 110/100 bp. T-155's USD conversion continues. |

A merchant election of 0 bp is a valid fee waiver. An absent or null election refers to the dated schedule. The journal and correspondent apply the customer's elected terms. Further duly published rows can introduce a new effective boundary for any market.

The bespoke dealing desk offers effective-segments, value-day, convert, allocations, graded-charge and reversal-split. The market calendar determines value dates. Conversion denomination and fee election are independent attributes. Beneficiary and partial-credit reports show the residual at the cumulative paid amount.
