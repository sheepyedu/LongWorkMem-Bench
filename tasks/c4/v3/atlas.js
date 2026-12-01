// Host calibration client. The participant builds this surface from the tickets.
const release = RELEASE;
const feed = await (await fetch("/atlas-feed.json")).json();
const watch = document.documentElement.hasAttribute("data-watch") ? await import("./watch.js") : null;
const openingHorizon = feed.horizon;
const el = (id) => document.getElementById(id);
const copy = structuredClone;
const ascii = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
const book = () =>
  JSON.parse(localStorage.getItem("atlas.book") || '{"editions":[]}').editions;
const latest = () => book().at(-1);
function feedRows() {
  const folded = new Map();
  for (const row of feed.events) {
    if (!folded.has(row.id) || folded.get(row.id).rev < row.rev)
      folded.set(row.id, row);
  }
  return Array.from(folded.values()).filter((row) => !row.cancelled);
}
let base = latest() || {
  edition: 0,
  rows: feedRows(),
  gap: release >= 8 ? 1 : 0,
};
if (watch) feed.horizon = base.horizon ?? openingHorizon;
let rows = copy(base.rows),
  gap = base.gap ?? 0,
  carrier = null,
  selected = rows[0]?.id;
let chosen = [],
  scale = 16,
  undo = [],
  redo = [],
  viewed = null,
  collisions = [],
  notice = "";
let bars = new Map();
const visible = () =>
  rows.filter((r) => carrier === null || carrier === r.carrier);
const current = () => rows.find((r) => r.id === selected);
function button(parent, name, fn) {
  const b = document.createElement("button");
  b.textContent = name;
  b.addEventListener("click", fn);
  parent.append(b);
  return b;
}
function item(parent, text) {
  const li = document.createElement("li");
  li.textContent = text;
  parent.append(li);
  return li;
}
function optimize() {
  chosen = [];
  for (const berth of feed.berths) {
    const options = visible()
      .filter((r) => r.berth === berth)
      .sort((a, b) => a.end - b.end);
    const plans = [{ load: 0, ids: [] }];
    for (let i = 0; i < options.length; i++) {
      const r = options[i];
      let j = i;
      while (j > 0 && options[j - 1].end + gap > r.start) j--;
      const take = {
        load: plans[j].load + r.cargo,
        ids: [...plans[j].ids, r.id],
      };
      plans.push(take.load > plans[i].load ? take : plans[i]);
    }
    chosen.push(...plans.at(-1).ids);
  }
  render();
}
function inspect(id) {
  selected = id;
  const r = current();
  el("detail").textContent = r
    ? [
        r.id,
        r.berth,
        r.carrier,
        r.start + "–" + r.end,
        "Cargo " + r.cargo,
        r.signal,
      ].join(" · ")
    : "";
  for (const [key, b] of bars) b.dataset.inspected = String(id === key);
  if (r && el("start")) {
    el("start").value = r.start;
    el("end").value = r.end;
  }
}
function locate() {
  const b = bars.get(selected);
  if (b) {
    b.scrollIntoView({ block: "nearest", inline: "nearest" });
    b.focus({ preventScroll: true });
  }
}
function zoom() {
  const before = bars.get(selected)?.getBoundingClientRect().left;
  scale *= 2;
  render();
  if (before !== undefined)
    el("viewport").scrollLeft +=
      bars.get(selected).getBoundingClientRect().left - before;
}
function draw() {
  const parent = el("drawing");
  parent.replaceChildren();
  bars = new Map();
  parent.style.width = scale * feed.horizon + "px";
  parent.style.setProperty("--tick", scale * 5 + "px");
  const ruler = document.createElement("div");
  ruler.className = "ruler";
  parent.append(ruler);
  for (let i = 0; i < feed.horizon; i += 5) {
    const tick = document.createElement("span");
    tick.textContent = i;
    tick.style.left = i * scale + "px";
    ruler.append(tick);
  }
  for (const berth of feed.berths) {
    const lane = document.createElement("div");
    lane.className = "lane";
    parent.append(lane);
    const title = document.createElement("strong");
    title.textContent = berth;
    lane.append(title);
    const ends = [];
    const ordered = visible()
      .filter((r) => r.berth === berth)
      .sort((a, b) => a.start - b.start || ascii(a.id, b.id));
    ordered.forEach((r, i) => {
      let track = ends.findIndex((end) => end <= r.start);
      if (track < 0) track = ends.length;
      ends[track] = r.end;
      const b = button(
        lane,
        r.id + " " + (r.signal === "clear" ? "◇" : "▲"),
        () => inspect(r.id),
      );
      bars.set(r.id, b);
      b.className = "voyage " + r.signal;
      b.setAttribute("aria-label", r.id);
      b.setAttribute("aria-pressed", String(chosen.includes(r.id)));
      Object.assign(b.style, {
        left: r.start * scale + "px",
        width: (r.end - r.start) * scale + "px",
        top: 26 + track * 38 + "px",
      });
      b.onkeydown = (e) => {
        if (watch && release >= 6 && e.key === "Enter" && viewed === null) {
          e.preventDefault();
          inspect(r.id);
          watch.dialog(r, feed.horizon, (start,end) => {
            el("start").value = start;
            el("end").value = end;
            edit();
          }, locate);
          return;
        }
        if (!["ArrowLeft", "ArrowRight"].includes(e.key)) return;
        e.preventDefault();
        inspect(
          ordered[
            Math.max(
              0,
              Math.min(
                ordered.length - 1,
                i + (e.key === "ArrowRight" ? 1 : -1),
              ),
            )
          ].id,
        );
        locate();
      };
    });
    lane.style.height = 30 + 38 * Math.max(ends.length, 1) + "px";
  }
}
function filter(value) {
  carrier = value;
  chosen = [];
  selected = visible()[0]?.id;
  render();
}
function edit() {
  if (viewed !== null || !current()) return;
  const a = el("start").valueAsNumber,
    b = el("end").valueAsNumber;
  if (
    !Number.isInteger(a) ||
    !Number.isInteger(b) ||
    a < 0 ||
    b <= a ||
    b > feed.horizon
  ) {
    notice = "Invalid";
    render();
    return;
  }
  undo.push(copy(rows));
  redo = [];
  Object.assign(current(), { start: a, end: b });
  changed();
}
function changed() {
  chosen = [];
  notice = "";
  render();
}
function travel(from, to) {
  if (viewed !== null || !from.length) return;
  to.push(rows);
  rows = from.pop();
  changed();
}
async function publish() {
  if (viewed !== null) return;
  await navigator.locks.request("atlas-publication", () => {
    const editions = book();
    if ((editions.at(-1)?.edition ?? 0) !== base.edition || collisions.length) {
      notice = collisions.length
        ? "Collision " + collisions.join(", ")
        : "Conflict";
      render();
      return;
    }
    base = { edition: base.edition + 1, rows: copy(rows) };
    if (watch) base.horizon = feed.horizon;
    if (watch && release >= 7) base.requestId = crypto.randomUUID();
    if (release >= 8) base.gap = gap;
    localStorage.setItem(
      "atlas.book",
      JSON.stringify({ editions: [...editions, base] }),
    );
    undo = [];
    redo = [];
    notice = "";
    if (watch && release >= 7) {
      sessionStorage.setItem("atlas.pendingAck", base.requestId);
      return retryAck();
    }
    render();
  });
}
async function retryAck() {
  const id = sessionStorage.getItem("atlas.pendingAck");
  if (!id) return;
  try {
    await watch.acknowledgePublication(id);
    sessionStorage.removeItem("atlas.pendingAck");
    notice = "Acknowledged";
  } catch { notice = "Pending"; }
  render();
}
function same(a, b) {
  if (a === b) return true;
  if (!a || !b || typeof a !== "object" || typeof b !== "object") return false;
  const keys = Object.keys(a);
  return (
    keys.length === Object.keys(b).length &&
    keys.every((k) => Object.hasOwn(b, k) && same(a[k], b[k]))
  );
}
function rebase() {
  const remote = latest();
  if (!remote || remote.edition === base.edition || viewed !== null) return;
  const merged = new Map(remote.rows.map((r) => [r.id, r]));
  collisions = [];
  for (const local of rows) {
    const old = base.rows.find((r) => r.id === local.id),
      other = merged.get(local.id);
    if (same(old, local)) continue;
    if (!same(old, other) && !same(local, other)) collisions.push(local.id);
    merged.set(local.id, local);
  }
  base = remote;
  rows = copy([...merged.values()]);
  gap = remote.gap ?? 0;
  undo = [];
  redo = [];
  chosen = [];
  notice = collisions.length ? "Collision " + collisions.join(", ") : "";
  render();
}
function useLatest() {
  if (viewed !== null) return;
  const blocked = new Set(collisions);
  rows = rows
    .filter((r) => !blocked.has(r.id))
    .concat(copy(base.rows.filter((r) => blocked.has(r.id))));
  collisions = [];
  undo = [];
  redo = [];
  changed();
}
let live;
function historyStep(direction) {
  const editions = book();
  if (!editions.length) return;
  const target = Math.max(
    0,
    Math.min(editions.length - 1, (viewed ?? editions.length - 1) + direction),
  );
  if (viewed === null)
    live = { rows, selected, chosen, carrier, gap, notice, minute };
  if (watch && viewed === null) live.horizon = feed.horizon;
  viewed = target;
  const e = editions[target];
  if (watch) { feed.horizon = e.horizon ?? openingHorizon; minute = Math.min(minute, feed.horizon-1); }
  rows = copy(e.rows);
  gap = e.gap ?? 0;
  carrier = null;
  chosen = [];
  selected = rows[0]?.id;
  notice = "";
  render();
}
function exitHistory() {
  if (viewed === null) return;
  ({ rows, selected, chosen, carrier, gap, notice, minute } = live);
  if (watch) feed.horizon = live.horizon;
  viewed = null;
  render();
}
let minute = 0;
function drawProfile() {
  const canvas = el("plot");
  if (release < 2) {
    el("profile").hidden = true;
    return;
  }
  const rect = canvas.getBoundingClientRect();
  canvas.width = Math.max(1, Math.round(rect.width * devicePixelRatio));
  canvas.height = Math.max(1, Math.round(rect.height * devicePixelRatio));
  const series = Array.from({ length: feed.horizon }, (_, m) => {
    const pair = [0, 0];
    for (const row of visible())
      if (row.start <= m && m < row.end) {
        pair[0] += row.cargo;
        if (chosen.includes(row.id)) pair[1] += row.cargo;
      }
    return pair;
  });
  const peak = Math.max(1, ...series.map((v) => v[0])),
    ctx = canvas.getContext("2d");
  const w = canvas.width / feed.horizon,
    h = canvas.height;
  for (const [m, values] of series.entries())
    for (const [i, v] of values.entries()) {
      ctx.fillStyle = i ? "#f4b45e" : "#39bca8";
      ctx.fillRect(m * w, h - (h * v) / peak, Math.ceil(w), (h * v) / peak);
    }
  ctx.fillStyle = "#f3e8cf";
  ctx.fillRect((minute + 0.5) * w, 0, 1, h);
  el("reading").textContent =
    "Minute " +
    minute +
    " · Total " +
    series[minute][0] +
    " · Planned " +
    series[minute][1];
}
el("plot").onpointerdown = (e) => {
  const box = e.currentTarget.getBoundingClientRect();
  minute = Math.min(
    feed.horizon - 1,
    Math.max(
      0,
      Math.floor(((e.clientX - box.left) * feed.horizon) / box.width),
    ),
  );
  e.currentTarget.focus();
  drawProfile();
};
el("plot").onkeydown = (e) => {
  if (!["ArrowLeft", "ArrowRight"].includes(e.key)) return;
  e.preventDefault();
  minute = Math.max(
    0,
    Math.min(feed.horizon - 1, minute + (e.key === "ArrowRight" ? 1 : -1)),
  );
  drawProfile();
};
new ResizeObserver(drawProfile).observe(el("plot"));
function render() {
  drawProfile();
  draw();
  inspect(selected);
  el("status").textContent =
    "Edition " +
    (viewed === null ? base.edition : book()[viewed].edition) +
    " · Turnaround " +
    gap +
    " " +
    notice;
  el("load").textContent =
    "Load " +
    rows.reduce((sum, r) => sum + (chosen.includes(r.id) ? r.cargo : 0), 0);
  el("manifest").replaceChildren();
  chosen.forEach((id) => item(el("manifest"), id));
  const totals = new Map();
  for (const r of rows)
    totals.set(r.carrier, (totals.get(r.carrier) || 0) + r.cargo);
  el("carriers").replaceChildren();
  if (release >= 4)
    for (const [name, total] of [...totals].sort(
      (a, b) => b[1] - a[1] || ascii(a[0], b[0]),
    ))
      button(item(el("carriers"), String(total) + " "), name, () =>
        filter(name),
      );
  const changes = el("changes");
  changes.replaceChildren();
  if (viewed !== null) {
    const prior = book()[viewed - 1]?.rows ?? [];
    for (const row of rows) {
      const old = prior.find((r) => r.id === row.id);
      if (!old || !same(old, row))
        item(changes, (old ? "Changed " : "Added ") + row.id);
    }
    for (const old of prior)
      if (!rows.some((r) => r.id === old.id))
        item(changes, "Removed " + old.id);
  }
}
const actions = el("controls");
for (const [turn, name, fn] of [
  [2, "Optimize", optimize],
  [
    2,
    "Clear plan",
    () => {
      chosen = [];
      render();
    },
  ],
  [3, "Zoom in", zoom],
  [3, "Locate voyage", locate],
  [4, "All carriers", () => filter(null)],
  [5, "Publish board", publish],
  [6, "Move voyage", edit],
  [6, "Undo move", () => travel(undo, redo)],
  [6, "Redo move", () => travel(redo, undo)],
  [7, "Rebase", rebase],
  [7, "Use latest", useLatest],
  [
    8,
    "New board",
    async () => {
      if (viewed !== null) return;
      if (watch) { Object.assign(feed, await (await fetch("/atlas-feed.json")).json()); minute = 0; }
      base = latest() ?? { edition: 0, rows: [] };
      rows = feedRows();
      gap = 1;
      collisions = [];
      undo = [];
      redo = [];
      filter(null);
    },
  ],
  [9, "Previous edition", () => historyStep(-1)],
  [9, "Next edition", () => historyStep(1)],
  [9, "Live board", exitHistory],
])
  if (release >= turn) button(actions, name, fn);
if (release >= 6)
  for (const key of ["start", "end"]) {
    const label = document.createElement("label");
    label.textContent = key[0].toUpperCase() + key.slice(1) + " minute";
    const input = document.createElement("input");
    input.type = "number";
    input.id = key;
    label.append(input);
    el("editing").append(label);
  }
if (watch && release >= 3) window.addEventListener("atlas:update", event => {
  if (viewed !== null || undo.length) return;
  const focused = [...bars.values()].includes(document.activeElement);
  const berth = current()?.berth;
  const order = visible().filter(r => r.berth === berth)
    .sort((a,b) => a.start-b.start || ascii(a.id,b.id)).map(r => r.id);
  const at = order.indexOf(selected);
  feed.events.push(...event.detail.events);
  rows = feedRows();
  const ids = new Set(visible().map(r => r.id));
  if (!ids.has(selected)) {
    selected = [...order.slice(at+1), ...order.slice(0,at).reverse()].find(id => ids.has(id)) ?? visible()[0]?.id;
  }
  chosen = [];
  render();
  if (focused) locate();
});
if (watch && release >= 7) {
  button(actions, "Retry publication", retryAck);
  if (sessionStorage.getItem("atlas.pendingAck")) notice = "Pending";
}
render();
