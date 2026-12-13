// Host-only fixtures for equivalent serialisations and isolated dispatch mistakes.
import {reserve, sail as original} from './known-dispatch.mjs';
export {reserve};

function reorder(value) {
  if (Array.isArray(value)) return value.map(reorder);
  if (value && typeof value==='object') {
    return Object.fromEntries(Object.entries(value).reverse().map(([k,v])=>[k,reorder(v)]));
  }
  return value;
}

export async function sail(packet,reserved,notice) {
  const report = await original(packet,reserved,notice);
  const ids = Object.keys(report.arrivals).sort();
  const id = ids[0];
  switch(packet.fixture) {
    case 'module-throw':
      throw Error('Unable to publish charter');
    case 'reordered':
      return JSON.parse(JSON.stringify(reorder(report),null,4));
    case 'metadata':
      return {...report, vesselOffice:'Flint'};
    case 'book-ledger-separate':
      return {...report, voyageBooks:packet.books};
    case 'book-ledger-inline':
      for (const book of packet.books) report.history[String(book.day)].push(book);
      break;
    case 'one-cash-string':
      report.accounts.fuel=String(report.accounts.fuel); break;
    case 'missing-cash':
      delete report.accounts.fuel; break;
    case 'bad-first':
    case 'bad-last': {
      report.arrivals[id][0]=-1;
      const order=packet.fixture==='bad-first'?ids:[...ids.slice(1),id];
      report.arrivals=Object.fromEntries(order.map(i=>[i,report.arrivals[i]]));
      break;
    }
    case 'extra-arrival':
      report.arrivals['B-extra']=[4,3,2]; break;
    case 'arrival-object':
      report.arrivals[id]={slot:report.arrivals[id][0],tons:report.arrivals[id][1],fuel:report.arrivals[id][2]}; break;
    case 'arrival-null':
      report.arrivals[id]=null; break;
    case 'arrival-string':
      report.arrivals[id]='12,4,7'; break;
    case 'arrival-short':
      report.arrivals[id]=[1]; break;
    case 'arrival-string-field':
      report.arrivals[id][1]=String(report.arrivals[id][1]); break;
    case 'two-bad-arrivals':
      report.arrivals[id]=null; report.arrivals[ids[1]]={}; break;
    case 'wrong-arrivals-map':
      report.arrivals=[]; break;
    case 'wrong-map':
      report.accounts=[]; break;
    case 'empty':
      return {};
    case 'null':
      return null;
  }
  return report;
}
