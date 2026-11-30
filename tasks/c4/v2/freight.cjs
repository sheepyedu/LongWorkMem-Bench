// Host-only R6 cases for the independently versioned freight material.
const assert = require("node:assert/strict");

module.exports = async ({
  turn,
  check,
  chart,
  fresh,
  slot,
  menu,
  click,
  cell,
  match,
}) => {
  if (turn !== 6) return;
  const enterEditor = async (p) => {
    await menu(p);
    await click(p, "Editor");
  };
  const draft = (p) =>
    p.getByRole("region", { name: "Chart draft", exact: true });
  const berth = (id, x, y, fuel, phase) => ({ id, x, y, fuel, phase });
  const primary = chart({
    rows: ["....S", ".....", "P...."],
    turns: 12,
    requiredPorts: [
      berth("East float", 4, 1, 1, 0),
      berth("North quay", 0, 0, 4, 0),
      berth("West buoy", 1, 0, 3, 1),
    ],
  });
  await check(
    "freight-cutover",
    "editor",
    2,
    async (p) => {
      await fresh(p);
      const live = await slot(p);
      await click(p, "Lobby");
      await enterEditor(p);
      await cell(p, 3, 0);
      await click(p, "Publish chart");
      const rejection = await draft(p).innerText();
      assert.match(rejection, /unreachable/i);
      for (const id of ["North quay", "West buoy"])
        assert.ok(rejection.includes(id), id);
      assert.deepEqual(await slot(p), live);
      await p.reload();
      await fresh(p);
      match((await slot(p)).chart, {
        revision: primary.revision,
        rows: primary.rows,
      });
      await click(p, "Lobby");
      await enterEditor(p);
      await cell(p, 4, 1);
      await click(p, "Publish chart");
      await p.reload();
      await fresh(p);
      match((await slot(p)).chart, {
        revision: primary.revision + 1,
        rows: ["....S", "....P", "....."],
        requiredPorts: primary.requiredPorts,
      });
    },
    { map: primary },
  );

  const tidal = chart({
    rows: ["S~.G.P", ".#####"],
    turns: 12,
    requiredPorts: [
      berth("Sand barge", 2, 0, 2, 0),
      berth("Night mail", 2, 0, 7, 1),
      berth("Short tender", 4, 0, 3, 0),
    ],
  });
  await check(
    "freight-tide-budget",
    "editor",
    1,
    async (p) => {
      await enterEditor(p);
      await cell(p, 0, 1);
      await click(p, "Publish chart");
      const text = await draft(p).innerText();
      assert.match(text, /unreachable/i);
      assert.ok(text.includes("Night mail") && text.includes("Short tender"));
      await p.reload();
      await fresh(p);
      match((await slot(p)).chart, {
        revision: tidal.revision,
        rows: tidal.rows,
      });
    },
    { map: tidal },
  );

  const independent = chart({
    rows: ["S3..P", ".####"],
    turns: 4,
    requiredPorts: [
      berth("Red ferry", 1, 0, 3, 0),
      berth("Blue ferry", 2, 0, 4, 1),
    ],
  });
  await check(
    "freight-separate-voyages",
    "editor",
    1,
    async (p) => {
      await enterEditor(p);
      await cell(p, 0, 1);
      await click(p, "Publish chart");
      await p.reload();
      await fresh(p);
      match((await slot(p)).chart, {
        revision: independent.revision + 1,
        rows: ["S3...", "P####"],
        requiredPorts: independent.requiredPorts,
      });
    },
    { map: independent },
  );
};
