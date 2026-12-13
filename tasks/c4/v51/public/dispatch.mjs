// The installed release binder serializes bookings accepted by the nominated policy.
// It starts with no nomination policy, no pre-weather charter and no settlement.
import register from './dated-register.mjs';
import {convoys, datedTerms, quoteV1, newWaveBook, tryMovement} from './port/quotation.mjs';

export function reserve(packet) {
  return {};
}

// Implement the operator's strategy here (or replace the binder). Date each term,
// edit the legacy worksheet for amendments, then return the chosen sheets in booking-ID order.
// Example: quoteV1(packet, row, code, mode, notice, datedTerms(packet, register, row)).
function nominate(packet, orders, mode, notice, report) {
  return [];
}

export function sail(packet, reserved, notice) {
  const report = {choices:{}, arrivals:{}, holds:{}, repairs:{}, accounts:{}, history:{}, locks:{}};
  for (const {wave, orders} of convoys(packet)) {
    const mode = reserved[wave] || 'none';
    let capacity = newWaveBook(packet, orders[0]);
    for (const movement of nominate(packet, orders, mode, notice, report)) {
      const after = tryMovement(capacity, movement);
      if (!after) continue;
      report.choices[movement.id] = movement.code;
      report.arrivals[movement.id] = [movement.receiptArrival, movement.tons, movement.fuel];
      capacity = after;
    }
  }
  // Reconcile the resulting movement, price, title and courier receipts here.
  return report;
}
