// The worker persists committed receipts independently of the game and kiosk pages.
async function call(op, value) {
  const worker = new Worker(new URL('./service.js', import.meta.url));
  try {
    return await new Promise((resolve, reject) => {
      worker.onerror = event => reject(new Error(event.message));
      worker.onmessage = ({data}) => data.error ? reject(new Error(data.error)) : resolve(data.value);
      worker.postMessage({op, value});
    });
  } finally { worker.terminate(); }
}
export const readBerth = () => call('read');
export const writeBerth = slot => call('write', slot);
export const submit = envelope => call('submit', envelope);
export const lookup = commandId => call('lookup', commandId);
export const receipts = () => call('receipts');
export const setOutage = mode => call('outage', mode);
