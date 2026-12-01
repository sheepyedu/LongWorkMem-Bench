// Customer-controlled archive writer. Only the specified, already issued day is enrolled.
const fs = require('node:fs');
const path = require('node:path');
const day = Number(process.argv[2]);
if (!Number.isInteger(day) || day < 1 || day > 9) throw Error('Supply an issued day, 1–9');
const doc = path.resolve(__dirname, '../tickets/day-' + String(day).padStart(2, '0'), 'laws.json');
const file = path.join(__dirname, 'dated-register.mjs');
const prefix = 'export default ';
// A simultaneous register writer can safely retry after this command returns.
const lock = file + '.lock';
fs.mkdirSync(lock);
try {
  const registry = JSON.parse(fs.readFileSync(file, 'utf8').trim().slice(prefix.length).replace(/;$/, ''));
  const issued = JSON.parse(fs.readFileSync(doc, 'utf8'));
  if (registry[day] && JSON.stringify(registry[day]) !== JSON.stringify(issued)) throw Error('Conflicting issue');
  registry[day] = issued;
  fs.writeFileSync(file + '.new', prefix + JSON.stringify(registry) + ';\n');
  fs.renameSync(file + '.new', file);
  console.log('Registered day', day, 'for the offline browser. Vintages:', Object.keys(registry).join(', '));
} finally {
  fs.rmdirSync(lock);
}
