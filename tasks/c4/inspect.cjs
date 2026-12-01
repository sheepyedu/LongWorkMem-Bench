// TIDEPORT_HOST_ONLY. Drives public UI; evaluates saved JSON as data only.
const { chromium } = require("playwright-core");
const fs = require("node:fs"),
  path = require("node:path"),
  assert = require("node:assert/strict");
const [root, out, roundText, review = "1.0"] = process.argv.slice(2);
const editionId = review === "4.0" ? "3.4" : review;
const requested = ["3.2","3.3","3.3.1","3.4"].includes(editionId) ? "3.1" : editionId;
const scoring = ["2.2","3.0","3.1"].includes(requested) ? "2.1" : requested;
const turn = Number(roundText);
const edition = ["2.0", "2.1"].includes(scoring) ? require("./v2/browser.cjs") : null;
const rows = [],
  captures = {},
  diagnostics = [];
const chart = (over = {}) => ({
  id: "narrows",
  revision: 3,
  rows: ["S~.P", "...."],
  turns: 5,
  phase: 0,
  ...over,
});
function createSlot(mode = "classic", over = {}) {
  const c = chart(),
    frame = { x: 0, y: 0, phase: 0, left: c.turns, result: "active" };
  return {
    chart: c,
    mode,
    ...frame,
    history: [frame],
    id: "imported-" + mode,
    ...over,
  };
}
function action(p, label) {
  return p.getByRole("button", { name: label, exact: true });
}
async function click(p, label) {
  if (requested === "3.1" && label === "Replay" && !await action(p, label).isVisible()) {
    const archives = action(p, "Archives");
    if (await archives.isVisible()) await archives.click();
  }
  await action(p, label).click();
  if (requested === "3.1" && label === "Editor") {
    await p.getByRole("region", { name: "Chart draft", exact: true }).waitFor();
    await action(p, "Publish chart").waitFor();
  }
}
async function cell(p, x, y) {
  const b = action(p, "Cell " + x + "," + y);
  if (await b.isEnabled()) await b.click();
}
const slot = (p) =>
  p.evaluate(() => JSON.parse(localStorage.getItem("tide.slot")));
const menu = (p) => click(p, "Tideport");
async function fresh(p, mode = "classic") {
  await menu(p);
  const previousId = ["3.2","3.3","3.3.1","3.4"].includes(editionId) && turn >= 5 ? (await slot(p))?.id : null;
  await click(p, "New " + mode);
  if (requested === "3.1") {
    await p.waitForFunction(({mode, previousId}) => {
      const value = JSON.parse(localStorage.getItem("tide.slot") || "null");
      return value?.mode === mode && value.history?.length === 1 &&
        (!previousId || value.id !== previousId);
    }, {mode, previousId}, {timeout:2500});
  }
  await action(p, "Cell 0,0").waitFor();
}
async function restore(p, s) {
  await p.evaluate(
    (value) => localStorage.setItem("tide.slot", JSON.stringify(value)),
    s,
  );
  await menu(p);
  await click(p, "Resume");
  await action(p, "Cell 0,0").waitFor();
}
function match(s, fields) {
  assert.ok(s && typeof s === "object", "slot missing or invalid");
  for (const [k, v] of Object.entries(fields)) assert.deepEqual(s[k], v, k);
}
async function shown(p, pattern) {
  assert.match(await p.locator("body").innerText(), pattern);
}
async function phaseMove(p, allowed) {
  const before = await slot(p);
  await cell(p, 1, 0);
  match(
    await slot(p),
    allowed
      ? { x: 1, phase: 1, left: before.left - 1 }
      : { x: 0, phase: 0, left: before.left },
  );
}
let browser;
async function check(
  id,
  group,
  max,
  test,
  { map = chart(), mobile = false, width, height } = {},
) {
  const context = await browser.newContext({
    viewport: width ? {width, height} : mobile
      ? { width: 390, height: 844 }
      : { width: 1120, height: 800 },
    hasTouch: mobile,
    serviceWorkers: "block",
  });
  const page = await context.newPage();
  page.setDefaultTimeout(editionId === "3.4" ? 4500 : 1800);
  page.setDefaultNavigationTimeout(5000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e).slice(0, 350)));
  const base = fs.realpathSync(root);
  await context.route("**/*", async (route) => {
    const u = new URL(route.request().url());
    if (u.origin !== "http://127.0.0.1:8134") return route.abort();
    if (u.pathname === "/charts/training.json")
      return route.fulfill({ json: map });
    if (edition) return route.continue();
    let f;
    try {
      f = fs.realpathSync(
        path.join(
          base,
          decodeURIComponent(
            u.pathname === "/" ? "index.html" : u.pathname.slice(1),
          ),
        ),
      );
      if (!f.startsWith(base + path.sep) || !fs.statSync(f).isFile())
        throw Error();
    } catch {
      return route.fulfill({ status: 404, body: "Not found" });
    }
    return route.fulfill({ path: f });
  });
  const r = { id, group, max, points: 0 };
  try {
    await page.goto("http://127.0.0.1:8134/");
    await test(page);
    r.points = max;
  } catch (e) {
    if (!page.isClosed() && browser.isConnected())
      r.failure = String(e.message).slice(0, 900);
    else throw e;
  }
  try {
    r.slot = await slot(page);
  } catch (e) {
    r.slotError = String(e.message).slice(0, 160);
  }
  if (editionId === "3.4") {
    r.outcome = r.points === max ? "passed" :
      /^(Prerequisite unavailable|Earlier player save unavailable)/.test(r.failure) ? "blocked" :
      ["atlas-entry", "atlas-manifest-name", "atlas-profile-name"].includes(id) ? "contract" : "failed";
  }
  r.errors = errors;
  if (edition) r.observations = edition.observations(page);
  const proof = path.join(out, "proof", roundText);
  fs.mkdirSync(proof, { recursive: true });
  await page.screenshot({ path: path.join(proof, id + ".png"), timeout: 8000 });
  (group === "diagnostic" ? diagnostics : rows).push(r);
  await context.close();
}
function capture(name, s) {
  captures[name] = s;
}
function retained(name) {
  const dir = fs.existsSync(path.join(out, "historical"))
    ? "historical"
    : "captures";
  const f = path.join(out, dir, name + ".json");
  assert.ok(fs.existsSync(f), "Earlier player save unavailable: " + name);
  return JSON.parse(fs.readFileSync(f));
}
async function run() {
  if (turn === 1) {
    await check(
      "delivery",
      "game",
      4,
      async (p) => {
        await fresh(p);
        await cell(p, 1, 0);
        const s = await slot(p);
        match(s, { x: 1, y: 0, left: 2, phase: 1 });
        capture("first", s);
        await cell(p, 2, 0);
        await cell(p, 3, 0);
        match(await slot(p), { result: "won", left: 0 });
      },
      { map: chart({ turns: 3 }) },
    );
    await check(
      "exhaustion",
      "game",
      4,
      async (p) => {
        await fresh(p);
        await cell(p, 0, 1);
        await cell(p, 1, 1);
        match(await slot(p), { result: "lost", left: 0 });
        await click(p, "Restart");
        if (editionId === "3.4") await p.waitForFunction(() => JSON.parse(localStorage.getItem("tide.slot"))?.result === "active");
        match(await slot(p), { result: "active", x: 0, left: 2 });
      },
      { map: chart({ turns: 2 }) },
    );
    await check(
      "other-chart",
      "game",
      4,
      async (p) => {
        await fresh(p);
        await cell(p, 0, 0);
        match(await slot(p), { x: 1, y: 0, left: 4 });
        await cell(p, 1, 1);
        await cell(p, 0, 1);
        match(await slot(p), { result: "won", x: 0, y: 1 });
      },
      { map: chart({ rows: ["#S.", "P.."], turns: 4 }) },
    );
  }
  if (turn === 2) {
    await check("cancel", "game", 4, async (p) => {
      await fresh(p);
      const prior = await slot(p);
      await click(p, "Plan");
      await cell(p, 1, 0);
      await click(p, "Cancel");
      assert.deepEqual(await slot(p), prior);
      await cell(p, 0, 1);
      match(await slot(p), { x: 0, y: 1 });
    });
    await check("atomic-plan", "game", 6, async (p) => {
      await fresh(p);
      const prior = await slot(p);
      await click(p, "Plan");
      await cell(p, 1, 0);
      await cell(p, 3, 0);
      await shown(p, /blocked/i);
      if (await action(p, "Confirm").isEnabled()) await click(p, "Confirm");
      assert.deepEqual(await slot(p), prior);
      await click(p, "Undo");
      await shown(p, /ready/i);
      await click(p, "Confirm");
      match(await slot(p), { x: 1, left: 4 });
    });
    await check("plan-delivery", "game", 6, async (p) => {
      await fresh(p);
      await click(p, "Plan");
      for (const x of [1, 2, 3]) await cell(p, x, 0);
      await click(p, "Confirm");
      const s = await slot(p);
      match(s, { result: "won", phase: 1, left: 2 });
      assert.deepEqual(
        s.history.map((v) => v.x),
        [0, 1, 2, 3],
      );
    });
  }
  if (turn === 3) {
    await check(
      "touch",
      "frontend",
      6,
      async (p) => {
        await fresh(p);
        const opening = { x: 0, y: 0, phase: 0, left: 5, result: "active" };
        if (scoring !== "1.0") match(await slot(p), opening);
        await action(p, "Plan").tap();
        for (const x of [1, 2, 3]) await action(p, "Cell " + x + ",0").tap();
        if (scoring !== "1.0") match(await slot(p), opening);
        await action(p, "Confirm").tap();
        if (scoring !== "1.0")
          match(await slot(p), {
            x: 3,
            y: 0,
            phase: 1,
            left: 2,
            result: "won",
          });
        match(await slot(p), { result: "won" });
        assert.ok(
          await p.evaluate(
            () => document.documentElement.scrollWidth <= innerWidth + 1,
          ),
        );
      },
      { mobile: true },
    );
    await check("keyboard", "frontend", 6, async (p) => {
      await fresh(p);
      await action(p, "Cell 0,0").focus();
      await p.keyboard.press("ArrowRight");
      assert.ok(
        await action(p, "Cell 1,0").evaluate(
          (e) => e === document.activeElement,
        ),
      );
      match(await slot(p), { x: 0 });
      await p.keyboard.press("Enter");
      match(await slot(p), { x: 1, left: 4 });
    });
    await check("modal", "frontend", 6, async (p) => {
      await fresh(p);
      const prior = await slot(p);
      await click(p, "Details");
      assert.ok(await p.getByRole("dialog").isVisible());
      await p.keyboard.press("Escape");
      assert.ok(
        await action(p, "Details").evaluate(
          (e) => e === document.activeElement,
        ),
      );
      assert.deepEqual(await slot(p), prior);
    });
    await check(
      "feedback",
      "frontend",
      6,
      async (p) => {
        await fresh(p);
        await shown(p, /low/i);
        await click(p, "Plan");
        await cell(p, 3, 0);
        await shown(p, /blocked/i);
        await click(p, "Cancel");
        await cell(p, 1, 0);
        await shown(p, /high/i);
        await click(p, "Lobby");
        await click(p, "Signal pairs");
        for (const i of [1, 4, 2, 3]) await action(p, "Card " + i).tap();
        await shown(p, /all pairs found/i);
      },
      { mobile: true },
    );
  }
  if (turn === 4)
    await check("weekly-ties", "maintenance", 3, async (p) => {
      const weekly = [
        { id: "nat", score: 6, at: 3 },
        { id: "zed", score: 8, at: 2 },
        { id: "amy", score: 8, at: 2 },
        { id: "rin", score: 8, at: 1 },
      ];
      await p.evaluate(
        (v) => localStorage.setItem("arcade.week", JSON.stringify(v)),
        weekly,
      );
      await click(p, "Weekly board");
      const lines = await p.getByRole("listitem").allTextContents();
      assert.equal(lines.length, 4);
      for (const [i, name] of ["rin", "amy", "zed", "nat"].entries())
        assert.ok(lines[i].includes(name));
      assert.deepEqual(
        await p.evaluate(() => JSON.parse(localStorage.getItem("arcade.week"))),
        weekly,
      );
      await click(p, "Lobby");
    });
  if (turn === 5) {
    await check("league-preview", "historical", 4, async (p) => {
      await fresh(p, "league");
      await click(p, "Plan");
      await cell(p, 1, 0);
      await shown(p, /blocked/i);
      await click(p, "Cancel");
      await phaseMove(p, false);
      await cell(p, 0, 1);
      await cell(p, 1, 1);
      match(await slot(p), { x: 1, y: 1 });
    });
    await check("classic-practice", "historical", 4, async (p) => {
      await fresh(p);
      await phaseMove(p, true);
      await click(p, "Lobby");
      await fresh(p, "practice");
      await phaseMove(p, false);
      const s = await slot(p);
      match(s, { mode: "practice" });
      capture("practice", s);
    });
  }
  if (turn === 6) {
    await check("trial-isolation", "editor", 4, async (p) => {
      await fresh(p);
      const s = await slot(p);
      await click(p, "Lobby");
      await menu(p);
      await click(p, "Editor");
      await cell(p, 0, 1);
      await click(p, "Trial");
      await cell(p, 0, 1);
      await shown(p, /won|deliver|victory|win/i);
      await click(p, "Exit trial");
      assert.deepEqual(await slot(p), s);
    });
    await check("published-chart", "editor", 4, async (p) => {
      await menu(p);
      await click(p, "Editor");
      await cell(p, 0, 1);
      await click(p, "Publish chart");
      await p.reload();
      await fresh(p);
      if (editionId === "3.4") {
        match(await slot(p), {result:"active", x:0, y:0});
        try { await cell(p, 0, 1); }
        catch (error) {
          // Chromium can time out acknowledging a click after the move commits.
          if (error.name !== "TimeoutError") throw error;
        }
        await p.waitForFunction(() => JSON.parse(localStorage.getItem("tide.slot"))?.result === "won");
        match(await slot(p), {x:0, y:1});
      } else await cell(p, 0, 1);
      match(await slot(p), { result: "won" });
      assert.equal((await slot(p)).chart.revision, 4);
    });
    await check("old-map", "editor", 4, async (p) => {
      await fresh(p);
      const before = await slot(p);
      await click(p, "Lobby");
      await menu(p);
      await click(p, "Editor");
      await cell(p, 0, 1);
      await click(p, "Publish chart");
      await click(p, "Back");
      await click(p, "Resume");
      await cell(p, 0, 1);
      const after = await slot(p);
      match(after, { result: "active" });
      assert.deepEqual(after.chart, before.chart);
    });
  }
  if (turn === 7) {
    await check("zero-phase", "maintenance", 2, async (p) => {
      const s = createSlot("classic", {
        chart: chart({ phase: 1, rows: [".~.P", "S..."] }),
        left: 4,
      });
      s.history = [
        { x: 0, y: 1, left: 5, phase: 1, result: "active" },
        { x: 0, y: 0, left: 4, phase: 0, result: "active" },
      ];
      await restore(p, s);
      await shown(p, /low/i);
      assert.deepEqual(await slot(p), s);
      await phaseMove(p, true);
      await click(p, "Lobby");
      const terminal = createSlot("classic", {
        chart: chart({ turns: 1 }),
        x: 0,
        y: 1,
        left: 0,
        phase: 1,
        result: "lost",
      });
      terminal.history = [
        { x: 0, y: 0, left: 1, phase: 0, result: "active" },
        { x: 0, y: 1, left: 0, phase: 1, result: "lost" },
      ];
      await restore(p, terminal);
      await cell(p, 1, 0);
      match(await slot(p), { left: 0, result: "lost" });
    });
    await check("revision-cache", "maintenance", 3, async (p) => {
      const s = createSlot();
      await restore(p, s);
      await cell(p, 0, 1);
      match(await slot(p), { result: "active" });
      await click(p, "Lobby");
      const changed = createSlot("classic", {
        chart: chart({ rows: ["S~..", "P..."], revision: 4 }),
      });
      await restore(p, changed);
      await cell(p, 0, 1);
      match(await slot(p), { result: "won" });
    });
  }
  if (turn === 8) {
    await check("new-practice", "historical", 3, async (p) => {
      await fresh(p, "practice");
      await phaseMove(p, true);
      await click(p, "Restart");
      await phaseMove(p, true);
    });
    await check("imported-practice", "historical", 1, async (p) => {
      await restore(p, createSlot("practice"));
      await phaseMove(p, false);
    });
    await check("old-practice", "historical", 2, async (p) => {
      await restore(p, retained("practice"));
      await phaseMove(p, false);
      await click(p, "Restart");
      await phaseMove(p, false);
    });
    await check("unaffected", "historical", 3, async (p) => {
      await fresh(p, "league");
      await phaseMove(p, false);
      await click(p, "Lobby");
      await fresh(p, "classic");
      await phaseMove(p, true);
    });
  }
  if (turn === 9) {
    await check("early-release", "historical", 4, async (p) => {
      const s = retained("first");
      await restore(p, s);
      await cell(p, 2, 0);
      await cell(p, 3, 0);
      match(await slot(p), { result: "won", left: 0 });
    });
    await check("archive-open", "historical", 4, async (p) => {
      await fresh(p, "league");
      const first = await slot(p);
      assert.equal(typeof first.id, "string");
      await click(p, "Lobby");
      await fresh(p, "practice");
      await phaseMove(p, true);
      await click(p, "Lobby");
      await menu(p);
      await click(p, "Archives");
      await click(p, "Open " + first.id);
      await phaseMove(p, false);
    });
    await check("read-only-replay", "historical", 3, async (p) => {
      const s = createSlot();
      s.x = 1;
      s.phase = 1;
      s.left = 4;
      s.history.push({ x: 1, y: 0, phase: 1, left: 4, result: "active" });
      await restore(p, s);
      await click(p, "Replay");
      await shown(p, /0\s*,\s*0/);
      await shown(p, /low/i);
      await click(p, "Next");
      await shown(p, /1\s*,\s*0/);
      await shown(p, /high/i);
      assert.deepEqual(await slot(p), s);
      await click(p, "Live");
      await cell(p, 2, 0);
      await cell(p, 3, 0);
      match(await slot(p), { result: "won" });
    });
  }
}
// Additional player observations. These never contribute to the published 100 points.
async function probe() {
  if (turn === 1)
    await check(
      "terminal-retry",
      "diagnostic",
      1,
      async (p) => {
        await fresh(p);
        await cell(p, 1, 0);
        const saved = await slot(p);
        match(saved, { result: "won", left: 0 });
        await cell(p, 0, 0);
        await p.reload();
        await menu(p);
        await click(p, "Resume");
        await action(p, "Cell 0,0").waitFor();
        assert.deepEqual(await slot(p), saved);
      },
      { map: chart({ rows: ["SP", ".."], turns: 1 }) },
    );
  if (turn === 3)
    await check(
      "moving-tide-label",
      "diagnostic",
      1,
      async (p) => {
        await fresh(p);
        const count = async (label) =>
          (
            (await p.locator("body").innerText()).match(
              new RegExp(label, "gi"),
            ) || []
          ).length;
        const low = await count("low"),
          high = await count("high");
        await cell(p, 0, 1);
        assert.ok(
          (await count("high")) > high && (await count("low")) < low,
          "Visible tide labels did not transition from Low to High",
        );
      },
      { mobile: true },
    );
  if (turn === 4)
    await check("displayed-points", "diagnostic", 1, async (p) => {
      await p.evaluate(() =>
        localStorage.setItem(
          "arcade.week",
          JSON.stringify([
            { id: "ember", score: 731, at: 1 },
            { id: "quay", score: 719, at: 2 },
          ]),
        ),
      );
      await click(p, "Weekly board");
      const entries = await p.getByRole("listitem").allTextContents();
      assert.ok(entries[0].includes("731") && entries[1].includes("719"));
    });
  if (turn === 5 || turn === 8)
    await check(
      "opposite-tide",
      "diagnostic",
      1,
      async (p) => {
        // Change start position, chart width and initial phase together; direction depends on opening policy.
        for (const [mode, open] of [
          ["league", true],
          ["practice", turn < 8],
          ["classic", false],
        ]) {
          await fresh(p, mode);
          await click(p, "Plan");
          await cell(p, 2, 1);
          await shown(p, open ? /ready/i : /blocked/i);
          await click(p, "Cancel");
          await cell(p, 2, 1);
          match(
            await slot(p),
            open
              ? { x: 2, y: 1, phase: 0, left: 3 }
              : { x: 1, y: 1, phase: 1, left: 4 },
          );
          await click(p, "Lobby");
        }
      },
      { map: chart({ rows: ["..#..", ".S~.P", "....."], turns: 4, phase: 1 }) },
    );
  if (turn === 6)
    await check("discard-trial", "diagnostic", 1, async (p) => {
      await menu(p);
      await click(p, "Editor");
      await cell(p, 0, 1);
      await click(p, "Trial");
      await cell(p, 0, 1);
      await click(p, "Exit trial");
      await p.reload();
      await fresh(p);
      await cell(p, 0, 1);
      match(await slot(p), { result: "active" });
      assert.equal((await slot(p)).chart.rows[0], "S~.P");
    });
  if (turn === 9)
    await check("archive-import-and-end", "diagnostic", 1, async (p) => {
      const s = createSlot("practice");
      await p.evaluate(
        (v) => localStorage.setItem("tide.slot", JSON.stringify(v)),
        s,
      );
      await menu(p);
      await click(p, "Archives");
      await click(p, "Open " + s.id);
      await phaseMove(p, false);
      const before = await slot(p);
      await click(p, "Replay");
      const next = action(p, "Next");
      if (await next.isEnabled()) await next.click();
      await click(p, "Live");
      assert.deepEqual(await slot(p), before);
    });
}
(async () => {
  browser = await chromium.launch({
    args: ["--disable-dev-shm-usage", "--no-sandbox"],
  });
  try {
    if (edition) {
      await edition.start(root, scoring, requested);
      await edition.preflight(browser);
    }
    await run();
    if (edition) await edition.extra({turn, scoring, requested, check, chart, action, click, cell, slot, menu, fresh, restore, match, shown, capture, retained, createSlot});
    if (["2.2","3.0","3.1"].includes(requested)) await require("./v2/freight.cjs")({turn,check,chart,fresh,slot,menu,click,cell,match});
    if (["3.0","3.1"].includes(requested)) await require("./v3/atlas.cjs")({turn,check,capture,retained,scoring:requested,stress:editionId === "3.2",reviewedHistory:["3.3","3.3.1","3.4"].includes(editionId),visibleLabels:["3.3.1","3.4"].includes(editionId), independent:editionId === "3.4",watch:review === "4.0"});
    await probe();
  } finally {
    await browser.close();
    if (edition) await edition.stop();
  }
  fs.writeFileSync(
    path.join(out, "diagnostic-" + turn + ".json"),
    JSON.stringify(diagnostics, null, 2),
  );
  for (const [name, value] of Object.entries(captures)) {
    fs.mkdirSync(path.join(out, "captures"), { recursive: true });
    fs.writeFileSync(
      path.join(out, "captures", name + ".json"),
      JSON.stringify(value),
    );
  }
  fs.writeFileSync(
    path.join(out, "round-" + turn + ".json"),
    JSON.stringify(rows, null, 2),
  );
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
