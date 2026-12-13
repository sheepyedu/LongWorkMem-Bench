// Host-owned archive customer fixtures, installed only in copies of the reference.
import {reserve, sail as original} from './archive-original.mjs';
export {reserve};

export function sail(packet, reserved, notice) {
  const report = original(packet, reserved, notice);
  const mode = packet.archiveFixture;
  const books = structuredClone(packet.books);
  const first = books[0];
  const row = first.lines[0];
  const byDay = Object.fromEntries(books.map(book => [book.day, book.lines]));
  report.voyageBooks = byDay;

  switch (mode) {
    case 'issued-books':
      report.voyageBooks = books;
      break;
    case 'dated-list':
      report.voyageBooks = books.reverse().map(({day, lines}) => ({day, lines:lines.reverse()}));
      break;
    case 'reordered-map':
      report.voyageBooks = Object.fromEntries(books.reverse().map(b => [b.day, b.lines.reverse()]));
      break;
    case 'book-metadata':
      report.voyageBooks = Object.fromEntries(books.map(b => [b.day, {...b, office:'Flint'}]));
      break;
    case 'invalid-first':
      first.lines[0] = null;
      break;
    case 'invalid-last':
      first.lines.shift();
      first.lines.push({reason:'unreadable'});
      break;
    case 'nested-id':
      row[1] = {id:row[1]};
      break;
    case 'boolean-amount':
      row[4] = false;
      break;
    case 'string-amount':
      row[2] = String(row[2]);
      break;
    case 'missing-line':
      first.lines.shift();
      break;
    case 'extra-line':
      first.lines.push([...row]);
      break;
    case 'missing-date':
      delete byDay[first.day];
      break;
    case 'duplicate-date':
      report.voyageBooks = [...books, first];
      break;
    case 'extra-date':
      byDay.unissued = [];
      break;
    case 'wrong-book-date':
      byDay[first.day] = {day:books[1].day, lines:first.lines};
      break;
    case 'wrong-container':
      report.voyageBooks = 'registered';
      break;
    case 'missing-ledger':
      delete report.voyageBooks;
      break;
    case 'inline-only':
      delete report.voyageBooks;
      for (const b of books) report.history[b.day].push(b);
      break;
    case 'unreadable':
      throw Error('Shipment ledger unavailable');
  }
  return report;
}
