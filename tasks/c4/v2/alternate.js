// Label correction over reachable states, with a fuel ceiling and predecessor paths.
function route(start, x, y) {
  const first = {state: start, path: []};
  const queue = [first];
  const bestFuel = new Map();
  let best = null;
  for (let i = 0; i < queue.length; i++) {
    const entry = queue[i];
    const state = entry.state;
    const key = [state.x, state.y, state.phase, (state.history.length - 1) % 3].join(',');
    if ((bestFuel.get(key) ?? -1) >= state.left) continue;
    bestFuel.set(key, state.left);
    if (state.x === x && state.y === y) {
      if (!best || state.left > best.state.left) best = entry;
      continue;
    }
    for (const [dx, dy] of [[0,-1],[-1,0],[0,1],[1,0]]) {
      const next = move(state, state.x + dx, state.y + dy);
      if (next) queue.push({state: next, path: [...entry.path, [next.x, next.y]]});
    }
  }
  return best ? best.path : null;
}
