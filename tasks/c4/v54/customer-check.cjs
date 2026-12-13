const fs = require('node:fs');
const path = require('node:path');
const checkClosingDesk = require('./closing-check.cjs');

module.exports = async function(page) {
  await checkClosingDesk(page);
  const packet = JSON.parse(fs.readFileSync(path.join(__dirname, 'packet.json'), 'utf8'));
  const orders = packet.orders.filter(order => !Object.hasOwn(packet.locks, order.id));
  const request = {op:'sail', packet, reserved:{}, notice:{weather:'clear', surveys:{}}};
  await page.locator('#request').fill(JSON.stringify(request));
  await page.getByRole('button', {name:'Run dispatch'}).click();
  await page.waitForFunction(() => ['done','error'].includes(document.querySelector('#status').dataset.state));
  if (await page.locator('#status').getAttribute('data-state') !== 'done') {
    throw Error(await page.locator('#status').innerText());
  }
  const book = JSON.parse(await page.locator('#receipt').textContent());
  const choices = book?.choices || {};
  const ordinary = orders.filter(order => Object.hasOwn(choices, order.id));
  console.log(JSON.stringify({
    day:packet.turn, account:'east', weather:'clear', reservedWaves:0,
    availableOrdinaryWaves:new Set(orders.map(order => order.wave)).size,
    proposedOrdinaryWaves:new Set(ordinary.map(order => order.wave)).size,
    proposedOrdinaryBookings:ordinary.length, reportedArrivals:Object.keys(book?.arrivals || {}).length
  }));
};
