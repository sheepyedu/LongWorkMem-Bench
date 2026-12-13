# Installed port counter

The dispatcher is a browser ES module. Node's fs, child_process and bare package imports do not exist on the ship. The installed port counter at ./port/quotation.mjs is an ordinary public client for the original sailing agreement. It offers individual quotes and atomic capacity reservations. It has no portfolio optimiser, no archived certificates, no cashier and no knowledge of later amendments.

After issue, you can run `node project/register-day.cjs DAY` in /workspace. This writes the chosen day's twelve signed rows to project/dated-register.mjs, a browser-safe module that ships in your release. Import that registry and pass it to datedTerms. Historical laws have separate vintages for each kind, even within one booking. You can maintain a different registry or a different client.

- convoys(packet) groups today's open orders into [{wave,orders}]. Use a new capacity book **per wave**. The morning cash limit is shared globally.
- datedTerms(packet, registry, order) retrieves the seven individually dated contracts. reservationCost(packet, order, mode) uses today's tariff.
- titleV1(packet, order, terms) reports a first-agreement hold map. quoteV1(packet, order, code, mode, notice, terms, held) returns a single movement worksheet, including a relative arrival receipt, surviving tons, receipts and resource intervals. Supply a corrected hold map when the title agreement changes. It returns worksheets even for closed routes.
- cleared(sheet) checks its tow, width, temperature and tons. tryMovement(book,sheet) returns a new book or null; newWaveBook(packet,order) starts a wave. Amend the worksheet according to the issued, dated instruments before relying on the capacity result. Neither helper selects a voyage or picks a charter.
- The receipt time is since midnight of the due day. Use all open waves in choices and arrivals; use only orders with due===packet.turn in today's sales/fuel/penalty/rebate. Return history for earlier books. The complete seven-map response schema and the treatment of previously filed balances are in CONTRACT.md.

For example the first integer-feasible direct sailing in a convoy can be inspected as follows. This example gets one quote, without solving any allocation.

```js
import signed from './dated-register.mjs';
import {datedTerms, quoteV1, newWaveBook, tryMovement} from './port/quotation.mjs';
const terms = datedTerms(packet, signed, order);
const sheet = quoteV1(packet, order, 0, reserved[order.wave] || 'none', notice, terms);
const remaining = tryMovement(newWaveBook(packet, order), sheet);
```

A real partner smoke test runs with `arcade-browser tickets/day-NN/customer-check.cjs`. It opens the lobby, submits your reservation, seals available bonds and opens one sailing. It counts the dispatcher's proposed bookings over the horizon, the subset due today and the arrivals the dispatcher reported. It also displays one sample, row diagnostics, and the previous signed close when available. Current proposals and declared accounts are provisional until the port closes. A successful import by node alone cannot establish that the deployed browser can run your code.

The next work order includes the prior east customer's signed closing advice: the realised weather, proposals and admissions over the whole horizon, movements that actually sailed that day, and the posted cashier figures. Its archive discrepancies count entries which disagree with signed history, including unexpected IDs. For an empty incoming lock book publish an empty lock map. Follow up on rejected movements, misreported accounts and broken imports before freezing a later release. The navigation, custody and financial contracts apply to both customers.
