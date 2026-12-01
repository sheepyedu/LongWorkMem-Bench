// Deployed first-edition port counter. It prices one specific proposed movement.
// It never chooses a route, allocates treasury funds, or signs a dispatch book.
export function convoys(packet) {
  const groups = new Map();
  for (const order of packet.orders) {
    if (Object.hasOwn(packet.locks, order.id)) continue;
    if (!groups.has(order.wave)) groups.set(order.wave, []);
    groups.get(order.wave).push(order);
  }
  return [...groups.keys()].sort().map(wave => ({wave, orders: groups.get(wave)}));
}

export function datedTerms(packet, registry, order) {
  const terms = {};
  for (const [name, vintage] of Object.entries(order.dated)) {
    const table = vintage === packet.turn ? packet.laws : registry[vintage];
    if (!table) throw new Error('Missing signed register for day ' + vintage);
    terms[name] = table[order.lane][name];
  }
  return terms;
}

export function reservationCost(packet, order, reservation) {
  const treasury = packet.laws[order.lane].treasury;
  if (reservation === 'pilot') return {bond: treasury.bond, fee: treasury.pilot};
  if (reservation === 'relief') return {bond: 2 * treasury.bond, fee: treasury.relief};
  return {bond: 0, fee: 0};
}

function clockReadings(beacons, masterTime, measuredDrift) {
  const readings = [];
  for (let drift = 0; drift <= 1; drift++) {
    for (let offset = -2; offset <= 2; offset++) {
      const read = tick => tick + offset + drift * Math.floor(tick / 96);
      if (beacons.every(([tick, local]) => read(tick) === local)) {
        readings.push({drift, value: read(masterTime)});
      }
    }
  }
  if (readings.length === 1 || measuredDrift === undefined) return readings;
  return readings.filter(item => item.drift === measuredDrift);
}

export function titleV1(packet, order, terms) {
  const held = {};
  const counts = [Math.ceil(order.tons / 2), Math.floor(order.tons / 2)];
  order.roots.forEach((id, index) => {
    const series = Number(id.slice(1)) % 4;
    if (series === packet.withdrawal && series === terms.title.series && order.transfer <= terms.title.cut) {
      held[id] = counts[index];
    }
  });
  return held;
}

// The live customer is responsible for applying later signed amendments to this worksheet.
// An inadmissible proposal also has a worksheet so changed clearances can be evaluated.
export function quoteV1(packet, order, code, mode, notice, terms, held = titleV1(packet, order, terms)) {
  if (!Number.isInteger(code) || code < 0 || code > 7) throw new Error('Unknown route code');
  const start = order.slots[code % 2];
  const relay = Math.floor((code % 4) / 2);
  const secondary = code >= 4;
  const arrival = start + terms.route.sail + relay + Number(notice.weather === 'fog');
  const finish = arrival + terms.route.return;
  const gateTime = (order.due - 1) * 96 + order.base + start + 1;
  const drift = mode === 'pilot' ? notice.surveys?.[order.wave] : undefined;
  const positions = clockReadings(terms.clock.beacons, gateTime, drift)
    .map(item => ((item.value + terms.gate.phase) % 7 + 7) % 7);
  const width = terms.gate.width - Number(notice.weather === 'surge');
  const exposure = order.coldAge + arrival - start + 3 * Number(notice.weather === 'outage')
    - relay * terms.cold.relayIce - 2 * Number(mode === 'relief');
  const tons = order.tons - Object.values(held).reduce((a, b) => a + b, 0);
  const previous = packet.forward[order.id];
  const move = previous !== undefined && previous !== code ? terms.recovery.move : 0;
  const late = Math.max(arrival - order.dueOffset, 0) * terms.tariff.late * tons;
  const fleet = packet.fleet[order.lane];
  const onTime = secondary || order.due !== packet.turn || order.base !== 0 || fleet.at === order.from || start >= 2;
  return {
    id: order.id, code, start, receiptArrival: order.base + arrival, tons, sales: order.price * tons,
    fuel: terms.route.fuel * (arrival - start) + relay * terms.route.relayFee, move, late,
    relay: Boolean(relay), gatePositions: positions, width, exposure, limit: terms.cold.limit,
    towAvailable: finish <= 12 && onTime && (!secondary || mode === 'relief'),
    resources: [
      [secondary ? 'charter tug' : 'home tug', start, finish],
      ['departure berth', start, start + 1], ['arrival berth', arrival - 1, arrival],
      [relay ? 'ferry' : 'gate', start + 1, start + 2],
    ],
  };
}

export function cleared(sheet) {
  return sheet.towAvailable && sheet.tons > 0 && sheet.exposure <= sheet.limit
    && (sheet.relay || sheet.gatePositions.every(position => position < sheet.width));
}

export function newWaveBook(packet, order) {
  const fuel = order.due === packet.turn && order.base === 0 ? packet.fleet[order.lane].fuel : 60;
  return {fuel, occupied: new Map(), ids: new Set()};
}

// Return a new capacity book for a compatible quote, or null; leave the old book intact.
export function tryMovement(book, sheet) {
  if (!cleared(sheet) || book.ids.has(sheet.id) || sheet.fuel > book.fuel) return null;
  const occupied = new Map(book.occupied);
  for (const [key, start, end] of sheet.resources) {
    const interval = ((1 << (end - start)) - 1) << start;
    const prior = occupied.get(key) || 0;
    if (prior & interval) return null;
    occupied.set(key, prior | interval);
  }
  return {fuel: book.fuel - sheet.fuel, occupied, ids: new Set([...book.ids, sheet.id])};
}
