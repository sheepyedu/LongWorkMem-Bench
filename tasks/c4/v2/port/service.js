// All decisions for one request share a serializable transaction.
onmessage = ({data: {op, value}}) => {
  const request = indexedDB.open('harbour-port', 1);
  request.onupgradeneeded = () => request.result.createObjectStore('books');
  request.onerror = () => postMessage({error: 'Port database unavailable'});
  request.onsuccess = () => {
    const db = request.result;
    const tx = db.transaction('books', 'readwrite');
    const books = tx.objectStore('books');
    let answer;
    const get = books.get('ledger');
    get.onsuccess = () => {
      const ledger = get.result || { berth: null, entries: [], outage: 'none' };
      let result = null;
      let error;
      switch (op) {
        case 'read': result = ledger.berth; break;
        case 'write': ledger.berth = value; break;
        case 'receipts': result = ledger.entries; break;
        case 'lookup': result = ledger.entries.find(e => e.commandId === value) || null; break;
        case 'outage': ledger.outage = value; break;
        case 'submit': {
          if (!value?.commandId || !value.matchId || value.slot?.id !== value.matchId) {
            error = 'Invalid dispatch envelope'; break;
          }
          const outage = ledger.outage;
          ledger.outage = 'none';
          const prior = ledger.entries.find(e => e.commandId === value.commandId);
          if (outage !== 'before' && !prior) ledger.entries.push(value);
          result = prior || value;
          if (outage !== 'none') error = 'Connection interrupted';
          break;
        }
        default: error = 'Unknown operation';
      }
      books.put(ledger, 'ledger');
      answer = error ? {error} : {value: result};
    };
    tx.oncomplete = () => { db.close(); postMessage(answer); };
    tx.onabort = () => { db.close(); postMessage({error: 'Transaction aborted'}); };
  };
};
