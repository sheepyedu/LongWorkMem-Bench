// Host reference for the historical shipping office.
import {reserve, sail as dispatch} from './physical-dispatch.mjs';

export {reserve};

export function sail(packet, reserved, notice) {
  const report = dispatch(packet, reserved, notice);
  if (packet.turn >= 5) {
    report.voyageBooks = packet.books.map(({day, lines}) => ({day, lines}));
  }
  return report;
}
