// Host-only integration journeys for the existing Signal Atlas contracts.
const assert = require("node:assert/strict");

module.exports = async function stress({ turn, test, open, feed, rows, bar, btn,
  region, click, selection, published, book, setMove }) {
  if (turn === 3) {
    await test("keyboard-ties", async p => {
      const ids = ["Z9", "a2", "z1"];
      const events = [2, 0, 1].map(i => ({
        ...rows[0], id: ids[i], start: 4, end: 14 - i,
      }));
      await open(p, {data: {...feed, events}});
      await bar(p, ids[0]).click();
      for (const [key, expected] of [
        ["ArrowRight", "a2"], ["ArrowRight", "z1"], ["ArrowRight", "z1"],
        ["ArrowLeft", "a2"], ["ArrowLeft", "Z9"],
      ]) {
        await p.keyboard.press(key);
        assert.ok(await bar(p, expected).evaluate(el => el === document.activeElement),
          "Focus expected on " + expected);
        assert.ok((await region(p, "Voyage inspector").innerText()).includes(expected));
      }
    });
  }
  if (turn === 4) {
    await test("literal-fleet", async p => {
      const events = rows.map((r, i) => ({...r, carrier: i < 2 ? "*" : "West"}));
      await open(p, {data: {...feed, events}});
      await btn(region(p, "Carrier index"), "*").click();
      await bar(p, "R4").waitFor({state: "hidden"});
      await selection(p, ["E7", "F2"], 13);
      await click(p, "All carriers");
      await selection(p, ["E7", "F2", "J9", "K6"], 20);
    });
  }
  if (turn === 6) {
    await test("partner-roundtrip", async p => {
      const partner = rows.map(r => ({...r, track: "rail-" + r.id,
        customs: { seals: [r.id, 2] }}));
      const original = {edition: 1, rows: partner};
      await open(p, {editions: [original]});
      await setMove(p, "E7", 1, 12);
      await click(p, "Publish board");
      const next = await published(p, 2);
      assert.deepEqual((await book(p))[0], original);
      const expected = partner.map(r => r.id === "E7" ? {...r, start: 1, end: 12} : r);
      for (const row of expected) {
        const actual = next.rows.find(r => r.id === row.id);
        assert.ok(actual, "Missing voyage " + row.id);
        for (const key of Object.keys(row)) assert.deepEqual(actual[key], row[key],
          "Publication changed " + row.id + "." + key);
      }
      assert.equal(next.rows.length, expected.length);
    });
  }
  if (turn === 9) {
    await test("nested-register", async p => {
      const before = rows.map(r => ({...r, customs: {zone: 2, seals: [1, 3]}}));
      const after = before.map(r => ({...r,
        customs: {seals: [1, r.id === "E7" ? 4 : 3], zone: 2},
      }));
      after.push({...rows[0], id: "Relief"});
      const editions = [before, after, before].map((data, i) => ({edition: i + 1, rows: data}));
      await open(p, {editions});
      await click(p, "Previous edition");
      if (!await bar(p, "Relief").isVisible()) await click(p, "Previous edition");
      await bar(p, "Relief").waitFor();
      const items = region(p, "Change register").getByRole("listitem");
      const changed = items.filter({hasText: /\bchanged[\s:：]+E7\b/i});
      const added = items.filter({hasText: /\badded[\s:：]+Relief\b/i});
      await changed.waitFor();
      await added.waitFor();
      assert.equal(await items.count(), 2);
      assert.equal(await changed.and(added).count(), 0, "Each change needs its own row");
      await click(p, "Live board");
      assert.deepEqual(await book(p), editions);
    });
  }
};
