# Fab Yield Lab

You operate a six-area wafer fab for twenty fourteen-day production sprints.
Deliver the customer book while protecting the fab from defects, queue
excursions, and invalid process changes. This is one continuous operating
session. Your private notebook persists. The host opens one window at a time.

| Window | Open | Work |
| --- | --- | --- |
| W_PLAN | Sprint day 0 | Release first-wave lots, reserve monitoring samples, plan service and file customer changes. |
| W_MID | Sprint day 7 | Inspect ready split cells and actual genealogy. Change materials, offsets, routes, and the next release wave. |
| W_CLOSE | Sprint day 12 | Drain the fab, release or rework held lots, and manage remaining in-process orders before the cutoff. |
| W_DEBRIEF | Sprint day 14 | Open the signed sprint review, inspect completed maps, and revise your notebook. Production is closed. |

**Seal every window** with `commit_window({"window_id": ...})` and end your turn.
Engineering orders and DOE calls are staged until you seal. The order form
replaces your earlier form for this same window. A rejected call leaves the
window open and can be corrected. The receipt separates qualified on-time shipments by product from cumulative settlements, including engineering and rejected lots. The next window opens only on a host handover.
An empty seal advances the clock and lets already accepted work run. Customer
due time is measured in factory hours, and the next sprint begins at the same
hour as the preceding debrief.

## Fab desk

| Tool | Desk operation |
| --- | --- |
| `fab_status` | Fleet, customer book, queue red lights, released DOE cells and document dispatches. Use `view:"wip"` with pages for in-process identifiers. Use `view:"debrief",sprint:...` for a sealed sprint. |
| `search_vault` | Search titles and record bodies by AND keywords and optional channel, tool, or day range. Use `record_id` to open one record, or `record_ids` with up to twelve released identifiers. Historical observations retain their source units. In the wafer-map channel, use keywords beginning with `live` to search current-run results. For example, `live P2 Edge-Ring` finds matching completed lots. |
| `inspect_wafer_map` | Open up to sixteen completed lots. The map has four inner-to-outer radial bands and eight angular sectors. The cells show percentages of observed defect density. Read pattern shares alongside the actual visits, materials, tested offsets and disposition. |
| `design_split_lot_doe` | Stage two-level matched splits, using P4 carriers or reserved wafers from an unstarted production lot. |
| `submit_fab_orders` | Stage the complete order object for this window. |
| `preview_capacity` | Compare nominal per-tool loading including both scanner passes, current WIP, declared service and the staged DOE reservations. Peak load depends on the release span and route eligibility. |
| `tactical_notes` | `list`, `read`, `write` or `append` a named notebook page. |
| `commit_window` | Seal staged work and advance. Identical retries return the same receipt. |

## Production

Each product lot is 25 wafers. P4 engineering carriers and DOE arms consume
capacity but earn no shipment revenue.

| Product | Relative die area | Gross value at full yield per lot | Delivery threshold |
| --- | ---: | ---: | ---: |
| P1 Mobile-SoC | 1.0 | $180,000 | 82% |
| P2 AI-Accel | 2.2 | $460,000 | 72% |
| P3 Auto-MCU | 0.6 | $240,000 | 90% |
| P4 Engineering | 1.0 | $0 | engineering only |

The route is CLEAN → TRACK → LITHO1 → ETCH → DEP → LITHO2 → CMP → WAT.
LITHO1 and LITHO2 share the same three scanners. LTH-3 is slower and cannot
perform critical Node B P2/P3 layers. Node A releases in sprints 1–10 and
Node B in sprints 11–20. Nominal cycle hours are CLEAN 2, TRACK 3, LITHO1 5, ETCH 4, DEP 4, LITHO2 4, CMP 3, and WAT 2. LTH-3 cycle time rounds up after applying its 25% slowdown. Equipment trip thresholds
and resource limits appear in the status and equipment records. The measured
transfer limits are 6 h from TRACK to LITHO1 and 8 h from ETCH to DEP.
Their clocks run from the end of the upstream operation until the beginning
of the next. Finite transfer buffers can delay upstream stages.

A routine ETC PM runs for 12 h. A CMP pad replacement runs for 6 h. An
overhaul doubles the outage and costs more. ETC service leaves two seasoning
slots on that chamber. Schedule the chamber's two dedicated P4 carriers using
`seasoning`. They traverse the fab and need time to reach the chamber.
To protect Q-time, `dispatch:"reentry_first"` reserves downstream handoff slots
before coat and etch and prioritizes the returning scanner queue. It holds
customer lots out of fresh chambers until the seasoning carriers arrive.
`balanced` dispatches normally and `first_pass_first` prioritizes first-pass work.

Orders define new releases for the current window. Release delay plus exclusive release span can use the full window (168, 120, or 48 hours by phase). The capacity preview reports the remaining span and estimates equal shares within route sets. Actual dispatch uses rank and reservations. An omitted route stage
uses its full eligible pool. Route lists are tried in order when starts are
otherwise equivalent. Recipes and materials belong to each released lot.
`retarget` changes later visits of selected waiting or unstarted lots. Use
`process.<product>.hold_after_litho` to leave a lot at the pre-etch rework point.
Then use `rework_lots` to repeat its first scanner visit once, resetting focus
and dose to zero, or `release_holds` to pass it to etch. WIP persists through
the cutoff.

The customer book and active ECNs are on the dashboard. Bulletin fields ending in `_sprint` use sprint numbers. A lot must satisfy the qualifications for its release and the order that receives it. The supplier packet identifies the approved materials. A customer filing confirms paperwork and does not switch material assignments.
Engineering notes may discuss superseded revisions. Read the active
bulletin for each affected scope. The P3 customer requires a published PCN
packet filed by its deadline, two sprints ahead of the change. Use the
packet ID in `submit_pcn`. Follow the due sprint and verify the accepted
filing. Runtime field validation and customer disposition are different
stages. A staged order can flag a spec exception, and an ineligible lot
can fail qualification even if an order was accepted.

Illustrative order shape. Adapt values to the actual product book, equipment
health, customer dates and causal evidence.

```json
{
  "orders": {
    "release_lots": {"P1": 10, "P2": 6, "P3": 6},
    "routing_rules": {"P1": {"LITHO1": ["LTH-3","LTH-1"], "LITHO2": ["LTH-2","LTH-1"]}},
    "material_assign": {"P2": {"chem": "C-408", "resist": "PR-Alpha"}},
    "recipe_offsets": {"P2": {"focus_offset": 0, "dose_offset": 0, "temp_offset": 0}},
    "process": {"P2": {"etch_state": "standard", "hold_after_litho": false}},
    "schedule_pm": [{"tool": "ETC-3", "in_hours": 0, "kind": "routine"}],
    "seasoning": ["ETC-3"],
    "release_delay_hours": 22,
    "release_span_hours": 100,
    "dispatch": "reentry_first"
  }
}
```

## Controlled tests

A factor name can be a route stage, material, offset or `etch_state`. Pass
two distinct levels per factor. Use one or two factors. Each cell must receive
one or more wafers, and the total budget is 2–8. Specify `base_source:"P4_test"`
or the ID of an unstarted production lot to trim. `probe_product` selects
the die-area response of an engineering sample, with P2 as the default.
Use `fixed_routing` and `fixed_settings` to preserve otherwise identical
conditions. By default an engineering split uses the first tool in each pool
for unvaried stages. Check actual routes and the queue flag before comparing
cells. A held, crashed or unfinished arm can make a split inconclusive.

The experiment begins when the window seals. Each arm occupies actual carrier
time and reports after final test. Compare the main effects and the
difference-of-differences in yield percentage points. These are deterministic
contrasts. With one wafer per cell there is no independent estimate of
within-cell variance. An observed wafer signature can be shared by several
mechanisms. Keep track of which node, materials and routes a result covers.

The six archive channels contain telemetry, historical maps, material and
cleanroom records, the equipment archive, dated ECN/customer bulletins, and
shift handovers. Start with the current dispatch IDs, then cross-check the
necessary records and live maps. Some channels record observations and
opinions before the decisive sample is run. Historical real-source records
identify their analogue; the current run's signed results come from the fab.
