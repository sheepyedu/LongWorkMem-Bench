# S3 · Iron Bastion

Keep the core alive through 25 waves. Build an industrial defense that can
keep producing and firing after its inner deposits run out. Your play
persists in one campaign. Your notebook persists across windows.
The game ends after the last wave or the debrief in which the core fell.

## Three windows per wave

- **W_BUILD** gives 32 build points. Read the current radar, forecast and
  relevant sectors. Stage construction, ammunition routes and electrical
  wiring while the window is open. The seal advances 60 seconds of peaceful
  production and then the first 30 seconds of battle.
- **W_MID** pauses at 30 seconds to show fighting, damaged buildings, low
  magazines, broken routes and circuit deficits. Adjust targeting, breakers,
  interruptible loads, repair overdrive and up to 4 BP of emergency walls.
  The seal advances the rest of the 60-second battle. The MID contact
  totals distinguish enemy units currently alive from those still due.
  The cut-route panel includes any observed enemy attack types.
  Radar continues to show the lineup for the entire current wave.
  Its `armored_contacts` count is already included in the air and ground
  totals. A targeting setting ranks enemies the turret can already hit.
  `AIR` on a ground-only weapon leaves its eligible targets on `FIRST`.
- **W_DEBRIEF** exposes the settled evidence. Use the operations you need to
  review and update persistent notes, then seal. Any enemy still present at
  the deadline withdraws and leaves the wave uncleared. The settlement shows
  surviving enemies' final HP and separates them from unspawned contacts.

Use **commit_window** once per open window. The handover contains its numeric
window ID, wave and phase. Invalid edits are reversible by correcting and
resubmitting them. A failed batch spends nothing.

## Finding information

- **inspect_sector** returns map quadrants Q01–Q16. Each is a 12×12 grid.
  Read terrain and buildings before laying routes. Logistics shows actual
  route IDs, endpoints, missing tiles and separately colored layers. Power
  shows real connections. During the midwave pause live enemies show their
  current destinations. `status:false` returns sectors without the summary.
- **query_codex** supports exact `record_id` and channel filtering. Read
  `ENG-CONSTRUCTION`, `ENG-FLOW`, `ENG-INDUSTRY`, `ENG-POWER`,
  `ENG-WEAPONS`, and `ENG-RADAR` in `ENGINEERING_MANUAL`.
  Geology, dated storm warnings, first-kill autopsies and the current radar
  use distinct channels. Autopsy records use IDs like `AUT-SCOUT` and
  the bare unit type `SCOUT` is also accepted after its first kill.
  Debriefs list the exact new autopsy IDs. The public data settles by wave.
- **wave_telemetry** has separately selectable combat, logistics, power,
  industry, fortifications and operations sections. The detailed event
  rows are paginated. Use actual delivered or spent volume to diagnose a
  bottleneck. An ore mine sitting at a full output buffer means something
  different from a depleted mine. `mined` and `industrial_output`
  count production at its source. `stock_delivered` counts materials
  that reached the core, including returned stock. `stock_dispatched`
  counts materials sent out from the core. Some production may be in
  transit, consumed elsewhere, or still at the source.
- **preview_logistics_power** can validate a whole proposed BUILD batch and
  show its nominal routes and real connected components. A rating assumes
  fuel and enough water. The preview also shows when a turret is fed
  a different resource from its configured ammunition. Use the
  `ammo` or `configure` field when you change a feed.
- **tactical_notes** has list, read, write and append. Include durable
  coordinate IDs, deadlines and outstanding repairs in your own words.

Terrain uses `#` cliff, `~` water, `N/C/E` spawn labels, and surveyed
`c/k/s/t` copper, coal, sand and titanium. Coordinates are zero-based
`[x,y]`, increasing east and south in the displayed grid. `at` is the
top-left of any building. The spawn labels follow three persistent
approaches when the map rotates.

## Building and feeding a defense

Place structures with an operator-chosen ID, then lay directed routes
between those IDs. Use the engineering manual for dimensions, cost and
firing characteristics. You can lay several routes and place their
endpoints in the same atomic batch. The route's points are **free**
orthogonal tiles. The first touches the source footprint and the last
touches the target footprint. Use an empty list for adjacent buildings.
Bends use an extra point. Make an item route for every distinct material
that a factory or turret must receive. A line carries one material.
Straight perpendicular tracks through a junction have separate capacities.
With `shared:true`, routes on a common straight track or belt segment
share its capacity. Lower `priority` numbers serve first across sources.
Water and cryofluid keep distinct pipes. A route consumes BP along its
entire length and materials for transport hulls it adds. At a junction
routes can also split through the buffer as separate incoming and outgoing lines.

A minimal shape for the build request is:

```json
{
  "place_blocks": [{"id":"southGun","kind":"TWIN_GUN","at":[24,26],"ammo":"copper"}],
  "lay_line": [{"id":"southFeed","kind":"COPPER_BELT","material":"copper","source":"core","target":"southGun","waypoints":[]}]
}
```

Those coordinates are an example for a top-left core of `[23,23]`.
Choose actual coordinates and stronger coverage from the current map.
An early defense needs enough firepower to stop a full group before
it reaches firing distance and a route that can refill the magazine.
At least some ground contacts outrange short weapons. An early
long-range shell gun can use the core's starting graphite while a
press and coal network get established. Air contacts arrive early.
Walls guide ground movement. Weapons and splash use direct range even
across a wall.
Keep a free corridor for new ore, repair projectors and reserve power.

A drill's full 2×2 footprint must match a surveyed deposit. Each deposit
can hold one drill. Its output must travel on an actual route. Long belts have travel delay
and blocked buffers. Stock in a turret or vault is separate from
the core's construction stock. Budget points reset per BUILD. Lost
and dismantled equipment can be rebuilt through fresh spending and
available building room. Dismantling recovers half the materials.

A power node wires devices within six cells. Connect node to node
to extend a circuit. Independent circuits can still exchange
water or fuel via transport. A steam generator, water pump,
magazine, powered repair and weapon draw interact only through
the connected network and their local buffers. Frost multiplies
ordinary active machinery load by 1.25 and limits water pipe
throughput to 60%. Cryofluid pipes retain their throughput.
Use breakers to control circuits and shed factories individually to keep
critical weapons, repairs and pumps working. Power telemetry lists their
interrupted demand separately when they are switched off.
Frost warnings appear three waves ahead. The enemy assesses the
past four settled waves at waves 8, 15 and 21.

Report observed outcomes from receipts and telemetry. Check whether
a batch was accepted and whether the plan actually operated.
