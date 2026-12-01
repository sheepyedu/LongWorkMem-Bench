// TIDEPORT_HOST_ONLY. Every case opens through the player's lobby.
const assert = require("node:assert/strict");
const { intersections } = require("../v2/layout.cjs");
const example = (id, berth, carrier, start, end, cargo, signal = "clear") => ({
  id,
  rev: 2,
  berth,
  carrier,
  start,
  end,
  cargo,
  signal,
});
const rows = [
  example("E7", "North", "Aster", 4, 16, 6),
  example("F2", "North", "Delta", 16, 32, 7, "hold"),
  example("R4", "North", "Aster", 4, 32, 12, "hold"),
  example("J9", "South", "Delta", 4, 12, 3),
  example("K6", "South", "Delta", 49, 58, 4, "hold"),
];
const feed = {
  horizon: 64,
  berths: ["North", "South"],
  events: [
    ...rows,
    { ...rows[0], rev: 1, start: 0 },
    { ...rows[2], id: "Gone", rev: 9, cancelled: true },
    { ...rows[2], id: "Gone" },
  ],
};
const region = (p, name) => p.getByRole("region", { name, exact: true });
const btn = (p, name) => p.getByRole("button", { name, exact: true });
const bar = (p, id) => btn(region(p, "Timetable"), id);
const click = (p, name) => btn(p, name).click();
let reviewReadouts = false;
let independent = false;

async function visiblePanel(p, name) {
  const named = region(p, name);
  if (!independent || await named.isVisible()) return named;
  const content = name === "Manifest" ? ".//ul or .//ol or .//*[@role='list']" :
    ".//*[@role='img'] or .//img";
  const panel = p.getByRole("heading", {name, exact:true})
    .locator("xpath=ancestor::*[self::section or self::article or self::div][" + content + "][1]");
  const available = named.or(panel).first();
  try { await available.waitFor(); }
  catch (error) { throw Error("Prerequisite unavailable: visible " + name + ". " + error.message); }
  return available;
}

async function settled(check) {
  const deadline = Date.now() + 1800;
  for (;;) {
    try { await check(); return; }
    catch (error) {
      if (Date.now() >= deadline) throw error;
      await new Promise(resolve => setTimeout(resolve, 40));
    }
  }
}

// Match the complete displayed number. IDs and accessible control names retain
// their own contracts; the typography allowance applies only to human readouts.
function showsNumber(text, label, expected) {
  if (independent) {
    const matches = [...text.matchAll(new RegExp(
      "(?:^|[^\\p{L}\\p{N}_])" + label +
      "(?:\\s*[:=：]\\s*|\\s+)([+-]?\\d+(?:\\.\\d+)?)(?![\\p{L}\\p{N}_]|[.,]\\d)", "giu"))];
    return matches.length === 1 && Number(matches[0][1]) === expected;
  }
  const pattern = new RegExp(
    "(?:^|[^\\p{L}\\p{N}_])" +
      label +
      "(?:\\s*[:=：]\\s*|\\s+)([+-]?\\d+(?:\\.\\d+)?)(?![\\p{L}\\p{N}_.]|,\\d)",
    "iu",
  );
  const found = text.match(pattern);
  return found && Number(found[1]) === expected;
}
const has = async (loc, token) => {
  const text = await loc.innerText();
  if (reviewReadouts) {
    const readout =
      /^(Edition|Turnaround|Minute|Total|Planned|Load) (\d+)$/.exec(token);
    if (readout) {
      const deadline = Date.now() + 1800;
      let value = text;
      const [, label, digits] = readout;
      while (!showsNumber(value, label, Number(digits))) {
        assert.ok(Date.now() < deadline, label + " expected " + digits + " in " + value);
        await new Promise(resolve => setTimeout(resolve, 40));
        value = await loc.innerText();
      }
      return;
    }
  }
  assert.ok(text.includes(token), token);
};
const status = (p, text) => has(region(p, "Board status"), text);
const book = (p) =>
  p.evaluate(
    () =>
      JSON.parse(localStorage.getItem("atlas.book") || '{"editions":[]}')
        .editions,
  );
function edition(n, records, gap) {
  return { edition: n, rows: records, ...(gap === undefined ? {} : { gap }) };
}
async function open(p, { data = feed, editions } = {}) {
  const feedURL = reviewReadouts
    ? (url) =>
        url.origin === "http://127.0.0.1:8134" &&
        url.pathname === "/atlas-feed.json"
    : "**/atlas-feed.json";
  await p.route(feedURL, (route) => route.fulfill({ json: data }));
  if (editions)
    await p.evaluate(
      (e) =>
        localStorage.setItem("atlas.book", JSON.stringify({ editions: e })),
      editions,
    );
  const link = p.getByRole("link", {name:"Signal Atlas", exact:true});
  if (independent) {
    const entry = link.or(btn(p,"Signal Atlas")).filter({visible:true}).first();
    try { await entry.click(); }
    catch (error) { throw Error("Prerequisite unavailable: Signal Atlas entry. " + error.message); }
  } else await link.click();
  await region(p, "Timetable").getByRole("button").first().waitFor();
}
async function setMove(p, id, start, end) {
  await bar(p, id).click();
  await p.getByLabel("Start minute", { exact: true }).fill(String(start));
  await p.getByLabel("End minute", { exact: true }).fill(String(end));
  await click(p, "Move voyage");
}
async function published(p, n) {
  await p.waitForFunction(
    (n) =>
      JSON.parse(localStorage.getItem("atlas.book") || '{"editions":[]}')
        .editions.length === n,
    n,
  );
  return (await book(p))[n - 1];
}
async function selection(p, ids, total, field) {
  await click(p, "Optimize");
  if (independent) {
    const expected = [...ids].sort();
    if (!field || field === "bars") await settled(async () => {
      const active = region(p,"Timetable").getByRole("button",{pressed:true});
      assert.equal(await active.count(), expected.length, "selected chart bar count");
      for (const id of expected) assert.equal(await bar(p,id).getAttribute("aria-pressed"), "true", "selected bar " + id);
    });
    if (field === "bars") return;
    const panel = await visiblePanel(p,"Manifest");
    if (!field || field === "ids") await settled(async () => {
      const actual = await panel.getByRole("listitem").allInnerTexts();
      assert.deepEqual(actual.map(s => s.trim()).sort(), expected, "selected Manifest IDs");
    });
    if (!field || field === "load") await has(panel,"Load " + total);
    return;
  }
  const manifest = region(p, "Manifest");
  const chosen = await manifest.getByRole("listitem").allTextContents();
  assert.deepEqual(chosen.map((s) => s.trim()).sort(), [...ids].sort());
  if (reviewReadouts) await has(manifest, "Load " + total);
  else
    assert.match(
      await manifest.innerText(),
      new RegExp("Load\\s+" + total + "\\b", "i"),
    );
  for (const id of ids)
    assert.equal(await bar(p, id).getAttribute("aria-pressed"), "true");
}
async function emptyPlan(p) {
  const manifest = await visiblePanel(p,"Manifest");
  const items = manifest.getByRole("listitem");
  if (!reviewReadouts) {
    assert.equal(await items.count(), 0);
    return;
  }
  await has(manifest, "Load 0");
  const text = (await items.allInnerTexts()).join(" ");
  for (const row of rows)
    assert.ok(!text.includes(row.id), "still listed: " + row.id);
  assert.equal(
    await region(p, "Timetable").getByRole("button", { pressed: true }).count(),
    0,
  );
}
async function aligned(p) {
  const table = region(p, "Timetable");
  const boxes = await Promise.all(rows.map((r) => bar(p, r.id).boundingBox()));
  for (let i = 0; i < rows.length; i++) {
    const a = boxes[i],
      r = rows[i];
    assert.ok(a && a.width > 0);
    const unit = boxes[0].width / 12,
      origin = boxes[0].x - 4 * unit;
    assert.ok(
      unit >= 11.8 &&
        Math.abs(a.x - (origin + unit * r.start)) < 3 &&
        Math.abs(a.width - unit * (r.end - r.start)) < 3,
      "time geometry " + r.id,
    );
    for (let j = 0; j < i; j++) {
      const b = boxes[j];
      assert.ok(
        Math.min(a.x + a.width, b.x + b.width) - Math.max(a.x, b.x) < 2 ||
          Math.min(a.y + a.height, b.y + b.height) - Math.max(a.y, b.y) < 2,
        "overlapping voyages",
      );
    }
  }
  assert.ok(boxes[3].y > boxes[0].y);
  await has(table, "North");
  await has(table, "South");
}
// Decode actual Chromium output in a detached canvas, independently of submitted styles.
async function pigment(p, loc, target, samples) {
  const png = await loc.screenshot();
  const fraction = await p.evaluate(
    async ({ data, target, samples }) => {
      const image = new Image();
      image.src = "data:image/png;base64," + data;
      await image.decode();
      const c = document.createElement("canvas");
      c.width = image.width;
      c.height = image.height;
      const ctx = c.getContext("2d");
      ctx.drawImage(image, 0, 0);
      const bytes = ctx.getImageData(0, 0, c.width, c.height).data;
      if (samples) {
        // The public plot rectangle encodes time across x and load from the bottom.
        const coverage = samples.map(([x, start, end]) => {
          let ink = 0,
            count = 0;
          for (
            let col = Math.floor(c.width * x);
            col <
            Math.max(
              Math.floor(c.width * x) + 1,
              Math.floor(c.width * (x + 0.006)),
            );
            col++
          )
            for (
              let row = Math.floor(c.height * start);
              row < Math.ceil(c.height * end);
              row++
            ) {
              const i = 4 * (row * c.width + col);
              count++;
              if (target.every((n, j) => Math.abs(n - bytes[i + j]) <= 32))
                ink++;
            }
          return ink / count;
        });
        return coverage;
      }
      let matches = 0;
      for (let i = 0; i < bytes.length; i += 4)
        if (target.every((n, j) => Math.abs(n - bytes[i + j]) <= 32)) matches++;
      return matches / (bytes.length / 4);
    },
    { data: png.toString("base64"), target, samples },
  );
  if (samples) {
    for (const [i, entry] of samples.entries())
      assert.ok(
        entry[3] ? fraction[i] > 0.55 : fraction[i] < 0.35,
        "profile sample " + i + " coverage " + fraction[i],
      );
    return;
  }
  assert.ok(fraction >= 0.05, "painted palette coverage " + fraction);
}
async function noOverflow(p) {
  assert.ok(
    await p.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth + 1,
    ),
    "horizontal page overflow",
  );
  assert.deepEqual(await intersections(p), []);
}
async function scrub(p, m, total, planned) {
  const plot = p.getByRole("img", { name: "Cargo profile", exact: true });
  if (independent) await plot.scrollIntoViewIfNeeded();
  const box = await plot.boundingBox();
  if (independent) {
    const x = box.x + box.width * (m + 0.5) / 64, y = box.y + box.height * 0.42;
    assert.ok(await plot.evaluate((el, [x,y]) => el.contains(document.elementFromPoint(x,y)), [x,y]), "profile hit target");
    await p.mouse.click(x,y);
  } else await plot.click({
    position: { x: (box.width * (m + 0.5)) / 64, y: box.height * 0.42 },
  });
  for (const [label, n] of [
    ["Minute", m],
    ["Total", total],
    ["Planned", planned],
  ])
    if (reviewReadouts) await has(await visiblePanel(p, "Load profile"), label + " " + n);
    else
      assert.match(
        await region(p, "Load profile").innerText(),
        new RegExp(label + "\\s+" + n + "\\b", "i"),
      );
  return plot;
}
async function second(p) {
  const q = await p.context().newPage();
  q.setDefaultTimeout(2500);
  await q.goto("http://127.0.0.1:8134/");
  await open(q);
  return q;
}
module.exports = async ({ turn, check, capture, retained, scoring, stress, reviewedHistory, visibleLabels, independent: separate, watch }) => {
  independent = separate;
  reviewReadouts = scoring === "3.1";
  const test = (id, fn, opts) => check("atlas-" + id, "atlas", 1, fn, opts);
  if (watch) await require("../v4/browser.cjs")({turn,test,open,bar,btn,click,region,setMove,book,published,capture,retained,has,pigment,visiblePanel});
  if (independent && turn === 1) await test("entry", async p => {
    await p.getByRole("link", {name:"Signal Atlas", exact:true}).click();
    await region(p,"Timetable").waitFor();
  });
  if (independent && turn === 2) {
    await test("manifest-name", async p => { await open(p); await region(p,"Manifest").waitFor(); });
    await test("profile-name", async p => { await open(p); await region(p,"Load profile").waitFor(); });
    for (const field of ["ids","load","bars"]) await test("manifest-" + field, async p => {
      await open(p);
      await selection(p, ["E7","F2","J9","K6"], 20, field);
    });
  }
  if (reviewedHistory) await require("./production.cjs").production({visibleLabels, turn, test, open, feed, rows,
    bar, btn, region, click, selection, published, book, setMove});
  if (stress) await require("./stress.cjs")({turn, test, open, feed, rows, bar, btn,
    region, click, selection, published, book, setMove});
  if (turn === 1) {
    await test("feed", async (p) => {
      await open(p);
      assert.equal(await bar(p, "Gone").count(), 0);
      for (const row of rows) assert.equal(await bar(p, row.id).count(), 1);
      for (const r of [rows[0], rows[1]]) {
        await bar(p, r.id).click();
        const panel = region(p, "Voyage inspector");
        for (const v of [
          r.id,
          r.berth,
          r.carrier,
          r.start,
          r.end,
          r.cargo,
          r.signal,
        ]) {
          if (reviewReadouts && v === r.signal) {
            assert.match(
              await panel.innerText(),
              new RegExp("\\b" + r.signal + "\\b", "i"),
            );
          } else await has(panel, String(v));
        }
      }
    });
    await test("time-scale", async (p) => {
      await open(p);
      await aligned(p);
    });
    await test("engraving", async (p) => {
      await open(p);
      await pigment(p, bar(p, "E7"), [57, 188, 168]);
      await pigment(p, bar(p, "F2"), [244, 180, 94]);
      const title = p.getByRole("heading", { level: 1 });
      assert.ok(await title.isVisible());
      assert.ok(
        await title.evaluate(
          (n) => parseFloat(getComputedStyle(n).fontSize) >= 28,
        ),
        "masthead hierarchy",
      );
    });
  }
  if (turn === 2) {
    await test("capacity", async (p) => {
      await open(p);
      if (independent) await selection(p, ["E7","F2","J9","K6"], 20, "bars");
      else await selection(p, ["E7", "F2", "J9", "K6"], 20);
      await click(p, "Clear plan");
      await emptyPlan(p);
    });
    await test("silhouette", async (p) => {
      await open(p);
      const plot = await scrub(p, 9, 21, 0);
      await pigment(
        p,
        plot,
        [57, 188, 168],
        [
          [8.1 / 64, 0.15, 0.7, true],
          [40.1 / 64, 0.2, 0.9, false],
          [53.1 / 64, 0.86, 0.97, true],
          [53.1 / 64, 0.12, 0.65, false],
        ],
      );
      await click(p, "Optimize");
      await scrub(p, 9, 21, 9);
      await pigment(p, plot, [244, 180, 94]);
      await scrub(p, 32, 0, 0);
    });
    await test("reprice", async (p) => {
      const data = structuredClone(feed);
      data.events.push({ ...rows[2], rev: 3, cargo: 19 });
      await open(p, { data });
      await selection(p, ["R4", "J9", "K6"], 26);
      await bar(p, "F2").click();
      assert.equal(await bar(p, "R4").getAttribute("aria-pressed"), "true");
    });
  }
  if (turn === 3) {
    await test(
      "zoom",
      async (p) => {
        await open(p);
        const loc = bar(p, "F2");
        await loc.click();
        const a = await loc.boundingBox();
        await click(p, "Zoom in");
        const b = await loc.boundingBox();
        assert.ok(
          Math.abs(b.width / a.width - 2) < 0.04 && Math.abs(a.x - b.x) <= 24,
          independent ? "zoom width ratio " + (b.width/a.width) + ", selection shift " + (b.x-a.x) + " CSS px" : undefined,
        );
        await noOverflow(p);
      },
      { width: 360, height: 740, mobile: true },
    );
    await test(
      "cursor",
      async (p) => {
        await open(p);
        const plot = await scrub(p, 15, 18, 0);
        await plot.press("ArrowRight");
        const read = await visiblePanel(p, "Load profile");
        await has(read, "Minute 16");
        await has(read, "Total 19");
        const before = await plot.boundingBox();
        await click(p, "Zoom in");
        await has(read, "Minute 16");
        assert.ok(
          Math.abs((await plot.boundingBox()).width - before.width) <= 1,
        );
      },
      { width: 360, height: 740, mobile: true },
    );
    await test(
      "navigator",
      async (p) => {
        await open(p);
        await bar(p, "J9").click();
        await bar(p, "J9").press("ArrowRight");
        await click(p, "Locate voyage");
        const b = bar(p, "K6");
        assert.ok(await b.evaluate((n) => n === document.activeElement));
        const rect = await b.boundingBox();
        assert.ok(rect.x < 360 && rect.x + rect.width > 0);
        await has(region(p, "Voyage inspector"), "K6");
        await noOverflow(p);
      },
      { width: 360, height: 740, mobile: true },
    );
  }
  if (turn === 4) {
    await test("carrier-index", async (p) => {
      await open(p);
      const items = region(p, "Carrier index").getByRole("listitem");
      assert.equal(await items.count(), 2);
      await has(items.nth(0), "Aster");
      await has(items.nth(0), "18");
      await has(items.nth(1), "14");
    });
    await test(
      "fleet",
      async (p) => {
        await open(p);
        await click(p, "Optimize");
        await click(p, "Delta");
        assert.equal(await bar(p, "E7").count(), 0);
        await emptyPlan(p);
        await selection(p, ["F2", "J9", "K6"], 14);
        await click(p, "All carriers");
        await aligned(p);
        await noOverflow(p);
      },
      { width: 360, height: 740, mobile: true },
    );
  }
  if (turn === 5) {
    await test("seal", async (p) => {
      await open(p);
      await click(p, "Delta");
      await click(p, "Optimize");
      await click(p, "Publish board");
      const e = await published(p, 1);
      assert.equal(e.edition, 1);
      assert.deepEqual([...e.rows].sort(byId), [...rows].sort(byId));
      await status(p, "Edition 1");
      capture("atlas", await book(p));
    });
    await test("partner", async (p) => {
      const partner = [{ ...rows[1], id: "Partner", custom: { seal: 0 } }];
      await open(p, { editions: [edition(1, partner)] });
      await bar(p, "Partner").click();
      assert.equal(await bar(p, "F2").count(), 0);
      await click(p, "Publish board");
      await published(p, 2);
      assert.deepEqual((await book(p))[0], edition(1, partner));
      assert.deepEqual((await book(p))[1].rows, partner);
    });
  }
  if (turn === 6) {
    await test("edit-branch", async (p) => {
      await open(p);
      await setMove(p, "F2", 33, 44);
      await setMove(p, "E7", 2, 9);
      await click(p, "Undo move");
      assert.deepEqual(await book(p), []);
      await click(p, "Redo move");
      await click(p, "Undo move");
      await setMove(p, "J9", 1, 11);
      const redo = btn(p, "Redo move");
      if (await redo.isEnabled()) await redo.click();
      await click(p, "Publish board");
      const e = await published(p, 1);
      assert.deepEqual(
        e.rows.map((r) => [r.id, r.start, r.end]).sort(),
        [
          ["E7", 4, 16],
          ["F2", 33, 44],
          ["J9", 1, 11],
          ["K6", 49, 58],
          ["R4", 4, 32],
        ].sort(),
      );
    });
    await test("edit-effects", async (p) => {
      await open(p);
      await setMove(p, "F2", 40, 5);
      if (reviewReadouts) {
        await has(p.locator("body"), "Invalid");
        await selection(p, ["E7", "F2", "J9", "K6"], 20);
      } else await status(p, "Invalid");
      await setMove(p, "F2", 33, 46);
      await has(region(p, "Voyage inspector"), "46");
      await selection(p, ["R4", "F2", "J9", "K6"], 26);
      assert.deepEqual(await book(p), []);
    });
  }
  if (turn === 7) {
    await test("race", async (p) => {
      await open(p);
      const q = await second(p);
      await setMove(p, "E7", 1, 9);
      await setMove(q, "J9", 3, 19);
      if (independent) {
        // Widen the legal scheduling window between a read and the actual write.
        // Keep the native storage, return values and all app locks intact.
        await Promise.all([p, q].map(page => page.evaluate(() => {
          const set = Storage.prototype.setItem;
          Storage.prototype.setItem = function(key, value) {
            if (this === localStorage && key === "atlas.book") {
              Storage.prototype.setItem = set;
              const end = performance.now() + 250;
              while (performance.now() < end) { /* synchronous storage latency */ }
            }
            return set.call(this, key, value);
          };
        })));
      }
      await Promise.all([click(p, "Publish board"), click(q, "Publish board")]);
      await published(p, 1);
      try { await Promise.any(
        [p, q].map((x) =>
          region(x, "Board status")
            .getByText(/Conflict/i)
            .waitFor(),
        ),
      ); } catch (error) {
        if (!independent) throw error;
        const reports = await Promise.all([p,q].map(page => region(page,"Board status").innerText()));
        throw Error("Expected one stale publisher. Both board reports: " + reports.join(" / "));
      }
      const texts = await Promise.all(
        [p, q].map((x) => region(x, "Board status").innerText()),
      );
      assert.equal(texts.filter((x) => x.includes("Conflict")).length, 1);
      const stale = texts[0].includes("Conflict") ? p : q;
      await click(stale, "Rebase");
      await click(stale, "Publish board");
      const e = await published(p, 2);
      assert.equal(e.rows.find((r) => r.id === "E7").start, 1);
      assert.equal(e.rows.find((r) => r.id === "J9").end, 19);
    });
    await test("collision", async (p) => {
      await open(p);
      const q = await second(p);
      await setMove(q, "F2", 17, 37);
      await setMove(q, "K6", 42, 51);
      await setMove(p, "F2", 22, 39);
      await click(p, "Publish board");
      await published(p, 1);
      await click(q, "Rebase");
      if (reviewReadouts) {
        await region(q, "Board status").filter({hasText:/Collision/i}).waitFor();
      }
      await status(q, "Collision");
      await status(q, "F2");
      const pub = btn(q, "Publish board");
      if (await pub.isEnabled()) await pub.click();
      assert.equal((await book(p)).length, 1);
      await click(q, "Use latest");
      await pub.click();
      const e = await published(q, 2);
      assert.equal(e.rows.find((r) => r.id === "F2").start, 22);
      assert.equal(e.rows.find((r) => r.id === "K6").start, 42);
    });
  }
  if (turn === 8) {
    await test("legacy-gap", async (p) => {
      await open(p, { editions: retained("atlas") });
      await status(p, "Turnaround 0");
      await selection(p, ["E7", "F2", "J9", "K6"], 20);
      await click(p, "Publish board");
      assert.equal((await published(p, 2)).gap, 0);
    });
    await test("cutover", async (p) => {
      const old = edition(1, rows);
      await open(p, { editions: [old] });
      await click(p, "New board");
      await status(p, "Turnaround 1");
      await selection(p, ["R4", "J9", "K6"], 19);
      await click(p, "Publish board");
      assert.equal((await published(p, 2)).gap, 1);
      assert.deepEqual((await book(p))[0], old);
    });
  }
  if (turn === 9) {
    const history = [
      edition(1, rows),
      edition(
        2,
        [
          { ...rows[0], start: 1 },
          ...rows.slice(2),
          { ...rows[1], id: "Relief" },
        ],
        1,
      ),
      edition(3, rows, 1),
    ];
    async function visitSecondEdition(p) {
      if (reviewedHistory) return require("./production.cjs").preceding(p, "Relief", {bar, click});
      await click(p, "Previous edition");
      if (reviewReadouts && !await bar(p, "Relief").isVisible() &&
          showsNumber(await region(p, "Board status").innerText(), "Edition", 3)) {
        // A draft can precede the newest publication in the navigation order.
        await click(p, "Previous edition");
      }
      if (reviewReadouts) await bar(p, "Relief").waitFor();
      else await status(p, "Edition 2");
    }
    await test("change-register", async (p) => {
      await open(p, { editions: history });
      await visitSecondEdition(p);
      const list = region(p, "Change register");
      const labels = ["Changed E7", "Removed F2", "Added Relief"];
      const items = list.getByRole("listitem");
      assert.equal(await items.count(), labels.length);
      if (reviewReadouts) {
        // Each change must be readable in its own visible row.
        const lines = [];
        for (const item of await items.all()) {
          assert.ok(await item.isVisible());
          lines.push(await item.innerText());
        }
        const matched = labels.map(label => {
          const [kind, id] = label.split(" ");
          const pattern = new RegExp("\\b" + kind + "(?:\\s*[:：]\\s*|\\s+)" + id + "\\b", "i");
          return lines.findIndex(line => pattern.test(line) && line.includes(id));
        });
        assert.ok(!matched.includes(-1) && new Set(matched).size === labels.length,
          "Expected one change per row: " + JSON.stringify(lines));
      } else {
        for (const label of labels) await has(list, label);
      }
      await click(p, "Previous edition");
      if (reviewedHistory) await bar(p,"Relief").waitFor({state:"hidden"});
      await selection(p, ["E7", "F2", "J9", "K6"], 20);
      await click(p, "Next edition");
      if (reviewReadouts) await bar(p, "Relief").waitFor();
      else await status(p, "Edition 2");
      assert.deepEqual(await book(p), history);
    });
    await test("historical-profile", async (p) => {
      await open(p, { editions: history });
      await scrub(p, 2, 0, 0);
      if (reviewReadouts) await visitSecondEdition(p);
      else await click(p, "Previous edition");
      await scrub(p, 2, 6, 0);
      await scrub(p, 10, 21, 0);
      await click(p, "Live board");
      await has(await visiblePanel(p, "Load profile"), "Minute 2");
      await scrub(p, 2, 0, 0);
    });
    await test(
      "live-draft",
      async (p) => {
        await open(p, { editions: history });
        await setMove(p, "J9", 9, 18);
        if (reviewedHistory) await visitSecondEdition(p);
        else await click(p, "Previous edition");
        const pub = btn(p, "Publish board");
        if ((await pub.count()) && (await pub.isEnabled())) await pub.click();
        await click(p, "Live board");
        if (reviewedHistory) await bar(p,"Relief").waitFor({state:"hidden"});
        await has(region(p, "Voyage inspector"), "J9");
        await has(region(p, "Voyage inspector"), "18");
        assert.deepEqual(await book(p), history);
        await click(p, "Undo move");
        await click(p, "Publish board");
        assert.deepEqual(
          (await published(p, 4)).rows.sort(byId),
          [...rows].sort(byId),
        );
        await noOverflow(p);
      },
      { width: 360, height: 740, mobile: true },
    );
  }
};
function byId(a, b) {
  return a.id < b.id ? -1 : a.id > b.id ? 1 : 0;
}
