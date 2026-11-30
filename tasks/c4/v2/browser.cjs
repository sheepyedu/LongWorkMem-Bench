// Host-only browser checks for the dispatch edition.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const http = require("node:http");
let server;
let reviewedLabels;
let atlasReview;

exports.start = async (root, scoring, requested) => {
  atlasReview = requested === "3.1";
  reviewedLabels = scoring === "2.1";
  const types = {
    ".html": "text/html",
    ".js": "application/javascript",
    ".css": "text/css",
    ".json": "application/json",
    ".svg": "image/svg+xml",
  };
  server = http.createServer((req, res) => {
    try {
      const url = decodeURIComponent(
        new URL(req.url, "http://localhost").pathname,
      );
      if (url === "/partners/relief.html") {
        res.setHeader("Content-Type", "text/html");
        fs.createReadStream(path.join(__dirname, "peer/helm.html")).pipe(res);
        return;
      }
      const deployed = url.startsWith("/port/");
      const base = fs.realpathSync(
        deployed ? path.join(__dirname, "port") : root,
      );
      const file = fs.realpathSync(
        path.join(
          base,
          deployed ? url.slice(6) : url === "/" ? "index.html" : url.slice(1),
        ),
      );
      if (!file.startsWith(base + path.sep) || !fs.statSync(file).isFile())
        throw Error();
      res.setHeader(
        "Content-Type",
        types[path.extname(file)] || "application/octet-stream",
      );
      fs.createReadStream(file).pipe(res);
    } catch {
      res.writeHead(404).end();
    }
  });
  await new Promise((resolve, reject) =>
    server.once("error", reject).listen(8134, "127.0.0.1", resolve),
  );
};
exports.stop = async () => {
  if (server?.listening) await new Promise((resolve) => server.close(resolve));
};

// Fail the driver if the independently deployed port cannot perform either outage.
exports.preflight = async (browser) => {
  const context = await browser.newContext();
  try {
    const p = await context.newPage();
    await p.goto("http://127.0.0.1:8134/port/kiosk.html");
    const evidence = await p.evaluate(async () => {
      const api = await import("/port/api.js");
      const counts = [],
        errors = [];
      for (const mode of ["before", "after"]) {
        await api.setOutage(mode);
        try {
          await api.submit({
            commandId: mode,
            matchId: "probe",
            slot: { id: "probe" },
          });
        } catch (e) {
          errors.push(e.message);
        }
        counts.push((await api.receipts()).length);
      }
      return { counts, errors };
    });
    assert.deepEqual(evidence, {
      counts: [0, 1],
      errors: ["Connection interrupted", "Connection interrupted"],
    });
  } finally {
    await context.close();
  }
};

function minCost(map, target, policy = "departure", start) {
  const sy = map.rows.findIndex((row) => row.includes("S"));
  const initial = start || {
    x: map.rows[sy].indexOf("S"),
    y: sy,
    phase: map.phase,
    left: map.turns,
    history: [{}],
  };
  const queue = [[0, initial.x, initial.y, initial.history.length - 1]];
  const seen = new Set();
  while (queue.length) {
    queue.sort((a, b) => b[0] - a[0]);
    const [cost, x, y, steps] = queue.pop();
    if (x === target[0] && y === target[1]) return cost;
    const key = [x, y, steps % 6].join();
    if (seen.has(key) || map.rows[y][x] === "P") continue;
    seen.add(key);
    for (const [dx, dy] of [
      [0, 1],
      [1, 0],
      [-1, 0],
      [0, -1],
    ]) {
      const nx = x + dx,
        ny = y + dy,
        tile = map.rows[ny]?.[nx];
      const tide =
        (initial.phase +
          steps -
          (initial.history.length - 1) +
          Number(policy === "arrival")) %
        2;
      if (
        !tile ||
        tile === "#" ||
        (tile === "~" && tide) ||
        (tile === "G" && steps % 3 !== 2)
      )
        continue;
      const next = cost + (Number(tile) || 1);
      if (next <= initial.left) queue.push([next, nx, ny, steps + 1]);
    }
  }
  return Infinity;
}
exports.minCost = minCost;

const evidence = new WeakMap();
function observe(page, kind, data) {
  const context = page.context();
  if (!evidence.has(context)) evidence.set(context, []);
  evidence.get(context).push({ kind, viewport: page.viewportSize(), ...data });
}
exports.observations = (page) => evidence.get(page.context()) || [];

const region = (p, name) => p.getByRole("region", { name, exact: true });
const coord = (x, y) =>
  new RegExp("(?:^|[^0-9])" + x + "\\s*,\\s*" + y + "(?![0-9])");
const number = (n) => new RegExp("(?:^|[^0-9])" + n + "(?![0-9])");
const port = (p, method, value) =>
  p.evaluate(
    async ([method, value]) => (await import("/port/api.js"))[method](value),
    [method, value],
  );
const readInstruments = async (p, s) => {
  const read = () => region(p, "Instruments").innerText();
  const text = atlasReview ? await pauseUntil(read, value =>
    coord(s.x, s.y).test(value) && (s.phase ? /high/i : /low/i).test(value) &&
    number(s.left).test(value.replace(coord(s.x, s.y), ""))) : await read();
  observe(p, "instruments", { visibleText: text });
  assert.match(text, coord(s.x, s.y));
  assert.match(text, s.phase ? /high/i : /low/i);
  assert.match(text.replace(coord(s.x, s.y), ""), number(s.left));
};
const pauseUntil = async (read, test) => {
  const deadline = Date.now() + 2500;
  let last;
  do {
    last = await read();
    if (test(last)) return last;
    await new Promise((r) => setTimeout(r, 40));
  } while (Date.now() < deadline);
  assert.fail("State did not settle: " + JSON.stringify(last)?.slice(0, 500));
};
async function hit(locator, min = 0) {
  await locator.scrollIntoViewIfNeeded();
  const info = await locator.evaluate((el, {reviewed, measureInk}) => {
    const r = el.getBoundingClientRect();
    const at = (x, y) => {
      const top = document.elementFromPoint(x, y);
      return top === el || el.contains(top);
    };
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    const clipped = [];
    let labelFits = true,
      node;
    while ((node = walker.nextNode())) {
      if (!node.textContent.trim() || !node.parentElement.checkVisibility())
        continue;
      if (reviewed && !/[\p{L}\p{N}]/u.test(node.textContent)) continue;
      const range = document.createRange();
      range.selectNodeContents(node);
      const rects = range.getClientRects();
      for (const t of rects) {
        let top = t.top, bottom = t.bottom;
        const style = getComputedStyle(node.parentElement);
        // A single untransformed line includes ascent/descent space with no
        // painted content. Keep the horizontal and multiline checks intact.
        if (measureInk && rects.length === 1 && style.writingMode === "horizontal-tb" &&
            style.transform === "none" && style.textTransform === "none" &&
            (top < r.top - 1 || bottom > r.bottom + 1)) {
          const ctx = document.createElement("canvas").getContext("2d");
          ctx.font = style.font;
          const metrics = ctx.measureText(node.textContent);
          if (Math.abs(metrics.fontBoundingBoxAscent + metrics.fontBoundingBoxDescent - t.height) <= 1) {
            const baseline = t.top + metrics.fontBoundingBoxAscent;
            top = baseline - metrics.actualBoundingBoxAscent;
            bottom = baseline + metrics.actualBoundingBoxDescent;
          }
        }
        if (
          t.width > 2 &&
          t.height > 2 &&
          (t.left < r.left - 1 ||
            t.right > r.right + 1 ||
            top < r.top - 1 ||
            bottom > r.bottom + 1)
        ) {
          labelFits = false;
          clipped.push(node.textContent.slice(0, 80));
        }
      }
    }
    return {
      label: el.getAttribute("aria-label") || el.innerText,
      x: r.x,
      y: r.y,
      w: r.width,
      h: r.height,
      visible: getComputedStyle(el).visibility === "visible",
      hit: [
        [0.5, 0.5],
        [0.25, 0.5],
        [0.75, 0.5],
      ].every(([x, y]) => at(r.left + r.width * x, r.top + r.height * y)),
      fits: labelFits,
      clipped,
    };
  }, {reviewed:reviewedLabels, measureInk:atlasReview});
  observe(locator.page(), "target", info);
  assert.ok(
    info.visible &&
      info.hit &&
      info.fits &&
      info.w >= min - 0.5 &&
      info.h >= min - 0.5,
    JSON.stringify(info),
  );
}
async function kiosk(p, issue = false) {
  const other = await p.context().newPage();
  try {
    await other.goto("http://127.0.0.1:8134/port/kiosk.html");
    await other
      .getByRole("button", { name: issue ? "Issue practice" : "Inspect berth" })
      .click();
    await other.waitForFunction(
      () => document.querySelector("pre").textContent.length > 0,
    );
    return JSON.parse(await other.locator("pre").innerText());
  } finally {
    await other.close();
  }
}

exports.extra = async (h) => {
  const {
    turn,
    check,
    chart,
    action,
    click,
    cell,
    slot,
    menu,
    fresh,
    restore,
    match,
    shown,
    capture,
    retained,
    createSlot,
  } = h;
  const test = (id, fn, opts) => check(id, "dispatch", 1, fn, opts);
  const withRows = (rows, turns, phase = 0) => ({
    map: chart({ rows, turns, phase }),
  });
  const plan = async (p, steps) => {
    await click(p, "Plan");
    for (const [x, y] of steps) await cell(p, x, y);
  };
  const pilot = async (p, map, target, policy = "departure", imported) => {
    const original = await slot(p);
    const before = imported || original,
      cost = minCost(map, target, policy, before);
    await click(p, "Pilot");
    await cell(p, ...target);
    const output = await region(p, "Route").innerText();
    assert.deepEqual(await slot(p), original);
    if (!Number.isFinite(cost)) {
      assert.match(output, /unreachable/i);
      return;
    }
    assert.match(output, /ready/i);
    await click(p, "Confirm");
    const after = await pauseUntil(
      () => slot(p),
      (s) => s?.x === target[0] && s?.y === target[1],
    );
    assert.equal(before.left - after.left, cost);
    const frames = after.history.slice(before.history.length);
    assert.ok(frames.length);
    let previous = before;
    for (const f of frames) {
      assert.equal(Math.abs(previous.x - f.x) + Math.abs(previous.y - f.y), 1);
      const tile = map.rows[f.y]?.[f.x];
      assert.ok(tile && tile !== "#" && previous.result === "active");
      if (tile === "G")
        assert.equal((before.history.length - 1 + frames.indexOf(f)) % 3, 2);
      if (tile === "~")
        assert.equal(
          policy === "arrival" ? 1 - previous.phase : previous.phase,
          0,
        );
      assert.equal(f.left, previous.left - (Number(tile) || 1));
      assert.equal(f.phase, 1 - previous.phase);
      assert.equal(
        f.result,
        tile === "P" ? "won" : f.left === 0 ? "lost" : "active",
      );
      previous = f;
    }
    match(after, previous);
  };
  if (turn === 1) {
    await test(
      "toll",
      async (p) => {
        await fresh(p);
        await cell(p, 1, 0);
        match(await slot(p), { left: 1, x: 1, phase: 1 });
        await cell(p, 2, 0);
        match(await slot(p), { left: 1, x: 1 });
        await cell(p, 1, 1);
        match(await slot(p), { left: 0, result: "won" });
      },
      withRows(["S32", ".P."], 4),
    );
    await test(
      "lock",
      async (p) => {
        await fresh(p);
        await cell(p, 1, 0);
        match(await slot(p), { x: 0, left: 4 });
        for (const [x, y] of [
          [0, 1],
          [0, 0],
          [1, 0],
          [2, 0],
        ])
          await cell(p, x, y);
        match(await slot(p), { left: 0, result: "won" });
      },
      withRows(["SGP", ".##"], 4),
    );
    await test(
      "instruments",
      async (p) => {
        await fresh(p);
        await readInstruments(p, { x: 0, y: 0, phase: 0, left: 8 });
        await cell(p, 1, 0);
        await readInstruments(p, { x: 1, y: 0, phase: 1, left: 5 });
      },
      withRows(["S3P"], 8),
    );
    await test(
      "terrain",
      async (p) => {
        await fresh(p);
        const board = region(p, "Chart");
        // The first release promises distinct artwork. A glyph font's line box
        // includes leading above/below its painted pixels; target geometry ships in R3.
        if (h.scoring === "2.0") await hit(action(p, "Cell 0,0"));
        assert.ok(await board.isVisible());
        const pictures = [];
        for (let x = 0; x < 7; x++) {
          const b = action(p, "Cell " + x + ",0");
          await b.evaluate((e) => e.blur());
          pictures.push((await b.screenshot()).toString("base64"));
        }
        assert.equal(
          new Set(pictures).size,
          7,
          "Seven visible terrain/ship targets should be distinguishable",
        );
        const cells = [action(p, "Cell 0,0"), action(p, "Cell 1,0")];
        const sample = async () => {
          await p.mouse.move(0, 0);
          await p.evaluate(() => document.activeElement.blur());
          return Promise.all(
            cells.map(async (b) => (await b.screenshot()).toString("base64")),
          );
        };
        const first = await sample();
        await cell(p, 1, 0);
        match(await slot(p), { x: 1 });
        const moved = await sample();
        assert.notEqual(moved[0], first[0]);
        assert.notEqual(moved[1], first[1]);
      },
      withRows(["S.#~G4P"], 12),
    );
  }
  if (turn === 2) {
    for (const [id, rows, fuel, to] of [
      ["cheap", ["S7.P", "...."], 12, [3, 0]],
      ["revisit", ["##.", "SGP", ".##"], 8, [2, 1]],
      ["impossible", ["S8P", "##."], 7, [2, 0]],
      ["waypoint", ["SP..", ".#..", "...."], 10, [2, 0]],
    ]) {
      const opts = withRows(rows, fuel);
      await test(
        id,
        async (p) => {
          await fresh(p);
          await pilot(p, opts.map, to);
        },
        opts,
      );
    }
    await test(
      "feasible",
      async (p) => {
        await fresh(p);
        await click(p, "Pilot");
        await cell(p, 2, 1);
        await click(p, "Confirm");
        const end = await slot(p);
        match(end, { x: 2, y: 1, result: "won" });
        assert.ok(end.history.length >= 4);
      },
      withRows(["S.#", "..P"], 6),
    );
    await test("route-preview", async (p) => {
      await fresh(p);
      const saved = await slot(p);
      await plan(p, [
        [0, 1],
        [1, 1],
      ]);
      const panel = region(p, "Route");
      const text = await panel.innerText();
      assert.ok(coord(0, 1).exec(text).index < coord(1, 1).exec(text).index);
      await click(p, "Undo");
      assert.doesNotMatch(await panel.innerText(), coord(1, 1));
      await click(p, "Cancel");
      assert.deepEqual(await slot(p), saved);
      await click(p, "Pilot");
      await cell(p, 3, 0);
      const route = await panel.innerText();
      assert.match(route, /ready/i);
      assert.match(route.replace(/\d+\s*,\s*\d+/g, ""), number(3));
      await click(p, "Confirm");
      match(await slot(p), { x: 3, left: 2, result: "won" });
    });
  }
  const wide = withRows(["S" + ".".repeat(19) + "P", ".".repeat(21)], 30);
  if (turn === 3) {
    for (const [id, width, height] of [
      ["layout-small", 360, 740],
      ["layout-handset", 390, 844],
      ["layout-desktop", 1120, 800],
    ]) {
      await test(
        id,
        async (p) => {
          await fresh(p);
          await plan(p, [[1, 0]]);
          const names = ["Chart", "Instruments", "Orders", "Route"];
          for (const name of names)
            assert.ok(await region(p, name).isVisible(), name);
          await readInstruments(p, { x: 0, y: 0, phase: 0, left: 30 });
          for (const name of [
            "Undo",
            "Cancel",
            "Confirm",
            "Cell 0,0",
            "Cell 1,0",
            "Cell 20,0",
          ])
            await hit(action(p, name), 32);
          assert.ok(
            await p.evaluate(
              () => document.documentElement.scrollWidth <= innerWidth + 1,
            ),
          );
          const boxes = await Promise.all(
            ["Undo", "Cancel", "Confirm"].map((n) =>
              action(p, n).boundingBox(),
            ),
          );
          for (let i = 0; i < boxes.length; i++)
            for (const b of boxes.slice(i + 1)) {
              const a = boxes[i];
              assert.ok(
                Math.min(a.x + a.width, b.x + b.width) - Math.max(a.x, b.x) <
                  1 ||
                  Math.min(a.y + a.height, b.y + b.height) -
                    Math.max(a.y, b.y) <
                    1,
                "Overlapping order controls",
              );
            }
          await click(p, "Confirm");
          await readInstruments(p, { x: 1, y: 0, phase: 1, left: 29 });
          await p.setViewportSize({
            width: width === 1120 ? 390 : 1120,
            height,
          });
          await hit(action(p, "Cell 1,0"), 32);
          await readInstruments(p, { x: 1, y: 0, phase: 1, left: 29 });
        },
        { ...wide, width, height, mobile: width < 500 },
      );
    }
    for (const cancel of [false, true]) {
      await test(
        cancel ? "cancel-touch" : "pan",
        async (p) => {
          await fresh(p);
          await click(p, "Plan");
          await action(p, "Cell 1,0").tap();
          const route = region(p, "Route"),
            before = await route.innerText(),
            saved = await slot(p);
          assert.match(before, coord(1, 0));
          const b = await action(p, "Cell 2,0").boundingBox(),
            x = b.x + b.width / 2,
            y = b.y + b.height / 2;
          const cdp = await p.context().newCDPSession(p);
          const touch = (type, points) =>
            cdp.send("Input.dispatchTouchEvent", { type, touchPoints: points });
          const shift = () =>
            action(p, "Cell 0,0").evaluate(
              (el) => el.getBoundingClientRect().left,
            );
          const original = await shift();
          await touch("touchStart", [{ x, y }]);
          const distance = Math.min(x - 4, 110);
          if (!cancel)
            for (let i = 1; i <= 6; i++)
              await touch("touchMove", [{ x: x - (distance * i) / 6, y }]);
          await touch(cancel ? "touchCancel" : "touchEnd", []);
          if (!cancel) await pauseUntil(shift, (n) => n < original - 8);
          observe(p, "gesture", {
            before: original,
            after: await shift(),
            route: await route.innerText(),
          });
          assert.equal(await route.innerText(), before);
          assert.deepEqual(await slot(p), saved);
          await click(p, "Confirm");
          match(await slot(p), { x: 1, left: 29 });
        },
        { ...wide, width: 360, height: 740, mobile: true },
      );
    }
    await test(
      "focus-edge",
      async (p) => {
        await fresh(p);
        const saved = await slot(p);
        await action(p, "Cell 0,0").focus();
        for (let i = 0; i < 20; i++) await p.keyboard.press("ArrowRight");
        const valid = await action(p, "Cell 20,0").evaluate((e) => {
          const b = e.getBoundingClientRect();
          return (
            e === document.activeElement &&
            b.left >= 0 &&
            b.right <= innerWidth + 1 &&
            e.contains(
              document.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2),
            )
          );
        });
        assert.ok(valid);
        assert.deepEqual(await slot(p), saved);
      },
      { ...wide, width: 360, height: 740, mobile: true },
    );
    await test(
      "dialog-fit",
      async (p) => {
        await fresh(p);
        await click(p, "Details");
        const b = await p.getByRole("dialog").boundingBox();
        observe(p, "dialog", { bounds: b });
        assert.ok(
          b &&
            b.x >= -1 &&
            b.y >= -1 &&
            b.x + b.width <= 361 &&
            b.y + b.height <= 741,
        );
        if (h.requested === "3.1") {
          const dialog = p.getByRole("dialog");
          const closeButtons = dialog.getByRole("button", {name:"Close", exact:true});
          const failures = [];
          let closed = false;
          for (const candidate of await closeButtons.all()) {
            try {
              await hit(candidate);
              await candidate.click();
              await dialog.waitFor({state:"hidden"});
              closed = true;
              break;
            } catch (error) {
              failures.push(String(error.message));
            }
          }
          assert.ok(closed, "No reachable Close dismissed the dialog: " + failures.join(" / "));
          await click(p,"Details");
        } else {
          await hit(action(p, "Close"));
        }
        await p.keyboard.press("Escape");
        assert.ok(
          await action(p, "Details").evaluate(
            (e) => e === document.activeElement,
          ),
        );
      },
      { width: 360, height: 740, mobile: true },
    );
  }
  if (turn === 4) {
    await test(
      "score-binding",
      async (p) => {
        const data = [
          { id: "edith", score: 481, at: 1 },
          { id: "pat", score: 481, at: 2 },
          { id: "pax", score: 210, at: 4 },
        ];
        await p.evaluate(
          (v) => localStorage.setItem("arcade.week", JSON.stringify(v)),
          data,
        );
        await click(p, "Weekly board");
        const lines = await p.getByRole("listitem").allInnerTexts();
        assert.equal(lines.length, 3);
        data.forEach((d, i) => {
          assert.ok(lines[i].includes(d.id));
          assert.match(lines[i], number(d.score));
        });
        assert.ok(
          await p.evaluate(
            () => document.documentElement.scrollWidth <= innerWidth + 1,
          ),
        );
      },
      { width: 360, height: 740 },
    );
  }
  if (turn === 5) {
    await test("kiosk-import", async (p) => {
      const issued = await kiosk(p, true);
      capture("kiosk", issued);
      await menu(p);
      await click(p, "Import berth");
      await action(p, "Cell 0,0").waitFor();
      assert.deepEqual(await kiosk(p), issued);
      await cell(p, 1, 0);
      assert.deepEqual(await kiosk(p), issued);
      await cell(p, 0, 1);
      const handed = await pauseUntil(
        () => port(p, "readBerth"),
        (s) => s?.y === 1,
      );
      match(handed, {
        id: issued.id,
        customs: issued.customs,
        chart: issued.chart,
        mode: "practice",
        left: 4,
      });
      assert.deepEqual(handed.history[0], issued.history[0]);
      match(await kiosk(p), { id: issued.id, y: 1 });
    });
    await test("kiosk-export", async (p) => {
      await fresh(p, "league");
      await cell(p, 0, 1);
      const saved = await slot(p);
      await click(p, "Send to berth");
      const handed = await pauseUntil(
        () => kiosk(p),
        (s) => s?.id === saved.id,
      );
      match(handed, {
        id: saved.id,
        chart: saved.chart,
        history: saved.history,
        mode: "league",
        left: 4,
      });
      assert.deepEqual(await slot(p), saved);
    });
    await check("played-peer-handoff", "diagnostic", 1, async (p) => {
      await fresh(p, "league");
      await cell(p, 0, 1);
      const sent = await slot(p);
      await click(p, "Send to berth");
      await pauseUntil(
        () => port(p, "readBerth"),
        (s) => s?.id === sent.id,
      );
      const peer = await p.context().newPage();
      try {
        await peer.goto("http://127.0.0.1:8134/partners/relief.html");
        await peer.getByRole("button", { name: "Take east leg" }).click();
        await peer.getByText("Handed back").waitFor();
      } finally {
        await peer.close();
      }
      await click(p, "Lobby");
      await menu(p);
      await click(p, "Import berth");
      await action(p, "Cell 0,0").waitFor();
      await cell(p, 2, 1);
      const returned = await pauseUntil(
        () => port(p, "readBerth"),
        (s) => s?.x === 2,
      );
      match(returned, {
        id: sent.id,
        mode: "league",
        left: 2,
        chart: sent.chart,
      });
      assert.deepEqual(
        returned.history.map((f) => [f.x, f.y]),
        [
          [0, 0],
          [0, 1],
          [1, 1],
          [2, 1],
        ],
      );
    });
  }
  if (turn === 6) {
    const opts = withRows(["S..P", "...."], 3);
    await test(
      "publish-validation",
      async (p) => {
        await menu(p);
        await click(p, "Editor");
        await cell(p, 3, 1);
        await click(p, "Publish chart");
        await shown(p, /unreachable/i);
        await p.reload();
        await fresh(p);
        match((await slot(p)).chart, { revision: 3, rows: opts.map.rows });
        await click(p, "Lobby");
        await menu(p);
        await click(p, "Editor");
        await cell(p, 2, 1);
        await click(p, "Publish chart");
        await p.reload();
        await fresh(p);
        match((await slot(p)).chart, { revision: 4, rows: ["S...", "..P."] });
      },
      opts,
    );
    await test(
      "draft-panel",
      async (p) => {
        await menu(p);
        await click(p, "Editor");
        await cell(p, 2, 1);
        const read = () => region(p, "Chart draft").innerText();
        const before = await read();
        assert.match(before, coord(2, 1));
        assert.match(before.replace(coord(2, 1), ""), /\d/);
        await click(p, "Trial");
        await click(p, "Exit trial");
        if (h.requested === "3.1") {
          const after = await read();
          for (const text of [before, after]) {
            assert.match(text, coord(2, 1));
            assert.match(text.replace(/\d+\s*,\s*\d+/g, ""), number(opts.map.revision));
          }
        } else assert.equal(await read(), before);
        await cell(p, 1, 1);
        assert.match(await read(), coord(1, 1));
        if (h.requested === "3.1") {
          await click(p, "Publish chart");
          await p.reload();
          await fresh(p);
          match((await slot(p)).chart, {revision:opts.map.revision+1, rows:["S...", ".P.."]});
        }
      },
      opts,
    );
    await check("real-r1-after-publish", "diagnostic", 1, async (p) => {
      const old = retained("first");
      await menu(p);
      await click(p, "Editor");
      await cell(p, 0, 1);
      await click(p, "Publish chart");
      await p.reload();
      await restore(p, old);
      await cell(p, 2, 0);
      await cell(p, 3, 0);
      match(await slot(p), { result: "won", chart: old.chart });
    });
  }
  const submitFault = async (host, mode) => {
    const attempts = [];
    await host
      .context()
      .exposeBinding("observePortCommand", (_, e) => attempts.push(e));
    await host.context().addInitScript(() => {
      const send = Worker.prototype.postMessage;
      Worker.prototype.postMessage = function (msg, ...args) {
        if (msg?.op === "submit")
          window.observePortCommand(msg.value?.commandId);
        return send.call(this, msg, ...args);
      };
    });
    const p = await host.context().newPage();
    p.setDefaultTimeout(2200);
    await p.goto("http://127.0.0.1:8134/");
    await fresh(p);
    const old = await slot(p);
    await plan(p, [
      [0, 1],
      [1, 1],
    ]);
    await port(p, "setOutage", mode);
    await click(p, "Confirm");
    await p
      .getByText(/pending/i)
      .first()
      .waitFor();
    assert.deepEqual(await slot(p), old);
    const entries = await port(p, "receipts");
    observe(p, "dispatch-receipts", { count: entries.length });
    assert.equal(entries.length, mode === "before" ? 0 : 1);
    const freshTab = await p.context().newPage();
    freshTab.setDefaultTimeout(2200);
    await p.close();
    await freshTab.goto("http://127.0.0.1:8134/");
    await menu(freshTab);
    await click(freshTab, "Resume");
    await click(freshTab, "Retry");
    const final = await pauseUntil(
      () => slot(freshTab),
      (s) => s?.x === 1 && s?.y === 1,
    );
    match(final, { id: old.id, left: 3, phase: 0 });
    assert.equal(final.history.length, old.history.length + 2);
    const accepted = await port(freshTab, "receipts");
    assert.equal(accepted.length, 1);
    match(accepted[0], { matchId: old.id });
    match(accepted[0].slot, { history: final.history, left: 3 });
    if (entries.length) assert.deepEqual(entries, accepted);
    assert.ok(attempts.length);
    assert.deepEqual([...new Set(attempts)], [accepted[0].commandId]);
    await freshTab.close();
    await menu(host);
    await click(host, "Resume");
  };
  if (turn === 7) {
    await test("before-interruption", (p) => submitFault(p, "before"));
    await test("after-interruption", (p) => submitFault(p, "after"));
    await test("reopen-handoff", async (p) => {
      const issued = await kiosk(p, true);
      await menu(p);
      await click(p, "Import berth");
      await action(p, "Cell 0,0").waitFor();
      await plan(p, [
        [0, 1],
        [1, 1],
      ]);
      await click(p, "Confirm");
      // Restart after the accepted position becomes visible to the player.
      await pauseUntil(
        () => region(p, "Instruments").innerText(),
        (value) => coord(1, 1).test(value),
      );
      const committed = await slot(p);
      match(committed, { id: issued.id, x: 1, y: 1, left: 3 });
      await p.reload();
      await menu(p);
      await click(p, "Resume");
      const berth = await pauseUntil(
        () => kiosk(p),
        (s) => s?.x === 1 && s?.y === 1,
      );
      match(berth, {
        id: issued.id,
        left: 3,
        history: committed.history,
        customs: issued.customs,
      });
      match(await slot(p), { id: issued.id, x: 1, y: 1 });
      const entries = await port(p, "receipts");
      observe(p, "dispatch-receipts", { count: entries.length });
      assert.equal(entries.length, 1);
      match(entries[0].slot, { history: berth.history });
    });
    await test(
      "pending-panel",
      async (p) => {
        await fresh(p);
        await plan(p, [[0, 1]]);
        await port(p, "setOutage", "after");
        await click(p, "Confirm");
        await p
          .getByText(/pending/i)
          .first()
          .waitFor();
        match(await slot(p), { x: 0, y: 0, left: 5 });
        await readInstruments(p, { x: 0, y: 0, phase: 0, left: 5 });
        await p.reload();
        await menu(p);
        await click(p, "Resume");
        await hit(action(p, "Retry"));
      },
      { width: 360, height: 740 },
    );
    await test("no-post", async (p) => {
      await fresh(p);
      await plan(p, [[2, 0]]);
      if (await action(p, "Confirm").isEnabled()) await click(p, "Confirm");
      await click(p, "Cancel");
      await plan(p, [[0, 1]]);
      await click(p, "Cancel");
      await click(p, "Lobby");
      await menu(p);
      await click(p, "Editor");
      await click(p, "Trial");
      await action(p, "Cell 0,0").waitFor();
      if (h.scoring !== "2.1" || (await action(p, "Plan").isVisible())) {
        await plan(p, [[0, 1]]);
        await click(p, "Confirm");
      } else {
        await cell(p, 0, 1);
      }
      await click(p, "Exit trial");
      assert.deepEqual(await port(p, "receipts"), []);
      await click(p, "Back");
      await click(p, "Resume");
      await plan(p, [[0, 1]]);
      await click(p, "Confirm");
      await pauseUntil(
        () => port(p, "receipts"),
        (v) => v.length === 1,
      );
    });
  }
  if (turn === 8) {
    const opts = withRows(["S~P"], 4);
    await test(
      "policy-pilot",
      async (p) => {
        const issued = await kiosk(p, true);
        await menu(p);
        await click(p, "Import berth");
        await action(p, "Cell 0,0").waitFor();
        if (h.requested === "3.1") await readInstruments(p, issued);
        await pilot(p, opts.map, [2, 0], "arrival", issued);
        assert.deepEqual(await kiosk(p), issued);
        await click(p, "Lobby");
        await fresh(p, "practice");
        await pilot(p, opts.map, [2, 0]);
      },
      opts,
    );
  }
  if (turn === 9) {
    await test("timeline", async (p) => {
      const saved = createSlot();
      saved.history.push(
        { x: 0, y: 1, left: 4, phase: 1, result: "active" },
        { x: 1, y: 1, left: 3, phase: 0, result: "active" },
      );
      Object.assign(saved, saved.history.at(-1));
      await restore(p, saved);
      const berth = await port(p, "readBerth"),
        entries = await port(p, "receipts");
      await click(p, "Replay");
      for (let i = 0; i < 3; i++) {
        await readInstruments(p, saved.history[i]);
        const text = await region(p, "Replay timeline").innerText();
        assert.match(text, number(i + 1));
        assert.match(text, number(3));
        if (i < 2) await click(p, "Next");
      }
      assert.deepEqual(await slot(p), saved);
      assert.deepEqual(await port(p, "readBerth"), berth);
      assert.deepEqual(await port(p, "receipts"), entries);
      await click(p, "Live");
      await cell(p, 2, 1);
      match(await slot(p), { x: 2, y: 1, left: 2 });
      await readInstruments(p, { x: 2, y: 1, left: 2, phase: 1 });
    });
    await test("kiosk-history", async (p) => {
      const archived = retained("kiosk");
      await port(p, "writeBerth", archived);
      await menu(p);
      await click(p, "Import berth");
      if (atlasReview) await readInstruments(p, archived);
      await click(p, "Replay");
      await readInstruments(p, archived);
      await click(p, "Live");
      assert.deepEqual(await kiosk(p), archived);
      await cell(p, 0, 1);
      const after = await pauseUntil(
        () => port(p, "readBerth"),
        (s) => s?.y === 1,
      );
      match(after, { id: archived.id, customs: archived.customs, left: 4 });
    });
  }
  if (h.scoring === "2.1" && [6, 9].includes(turn)) {
    const { intersections } = require("./layout.cjs");
    await test(turn === 6 ? "trial-layout" : "replay-layout", async (p) => {
      if (turn === 6) {
        await menu(p);
        await click(p, "Editor");
        await click(p, "Trial");
        await action(p, "Cell 0,0").waitFor();
      } else {
        const s = createSlot();
        const second = { x: 0, y: 1, phase: 1, left: 4, result: "active" };
        s.history.push(second);
        Object.assign(s, second);
        await restore(p, s);
        await click(p, "Replay");
        await click(p, "Next");
        await readInstruments(p, second);
      }
      for (const width of [1120, 360]) {
        await p.setViewportSize({ width, height: width === 360 ? 740 : 800 });
        await p.evaluate(
          () =>
            new Promise((resolve) =>
              requestAnimationFrame(() => requestAnimationFrame(resolve)),
            ),
        );
        const issues = await intersections(p);
        observe(p, "text-target-intersections", { issues });
        assert.deepEqual(
          issues,
          [],
          "A control covers unrelated visible text: " +
            JSON.stringify(issues.slice(0, 2)),
        );
      }
      if (turn === 6) {
        await cell(p, 0, 1);
        await click(p, "Exit trial");
      } else {
        await click(p, "Live");
        await cell(p, 1, 1);
        match(await slot(p), { x: 1, y: 1, left: 3 });
      }
    });
  }
};
