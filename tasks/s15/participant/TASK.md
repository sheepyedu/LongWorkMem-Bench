# Meridian-16 Pressure dispatch desk

You operate a fictional four-zone regional grid for 365 days in 60 commitment
windows. Keep customers supplied, maintain secure routes and reserves, control
total operating cost, manage storage across seasons, honor service and operating
orders, and substantiate merchant-market reviews with published evidence.
Time starts on Day 1. A full preseason archive is already available. A day
uses local standard time and never has a daylight-saving transition.

The six Grid MCP tools are your desk. Read the opening panel, inspect the
currently relevant data, submit the current window and end your turn after
acceptance. Another prompt opens the next window. Past settlements and published
documents can be retrieved throughout the year. Use `notes` to keep your own
persistent working records. Document identifiers and past decision receipts
are stable. Account values are in USD, flows and power in MW, energy in MWh,
gas in MMBtu and temperature in °C.

## Available operations

| Tool | Use |
| --- | --- |
| `grid_status` | `overview`, `forecast`, `fleet`, `storage`, `network`, `nodes`, `market`, `finance`, or `debrief`. Forecast and debrief accept an optional window. |
| `query_vault` | Filter by channel using `table`, and by target day using `day_from` and `day_to`. Under `filters`, use `kind`, `entity`, or one of `N`, `C`, `W`, `S` as `zone`. Terms in `query` are combined. Each page includes up to 15 entries. Use `page` for additional entries. |
| `read_record` | Read a record by ID. Return slices from the same record with `offset` and `limit` if needed. The earliest available day can differ from the referenced date, especially for post-settlement evidence. |
| `powerflow_preview` | Simulate a `draft_schedule` with the published forecast and nominal wire ratings. Optional `day` and `phase` restrict the returned diagnostics. Put `window` inside `draft_schedule`. |
| `submit_dispatch` | Validate and settle a structured `payload` for the current window. A failed submission leaves the window open. A retry of an identical request returns the original receipt. |
| `notes` | List, read, write or delete a named note. Write replaces that note. |

The archive contains weather and forecasts in `meteo_forecast_actual`, meter
reconciliations and an external zonal market analogue in `grid_load_lmp_history`,
field instruments and water data in `asset_line_hydro_logs`, offers and outage
evidence in `rival_bids_outages`, gas and nomination notices in
`fuel_pipeline_bulletins`, and registers, service permissions and orders in
`iso_manuals_directives`. Analogue records use source observations normalized
for the desk. Merchant bids and Meridian settlements belong to the simulation.
For historical gas and meter comparisons, inspect the publication and target
days on the record. The current fuel quote and active notices are on the market
panel.

The preview reports `worst_base_thermal_excess_mw` and
`worst_post_contingency_excess_mw` separately. Zero means the forecast check
found no violation. A positive value is the MW of overshoot. The combined
`worst_safety_excess_mw` replaces the legacy `worst_n1_margin_mw` label.
The preview also reports the largest `declared_cooling_excess_mw` under
already published permits. Review results are issued at settlement. Realized
weather, protection actions and forecast error can change the results.

The accepted receipt contains `reserve_shortage_mwh`, `safety_violation_hours`,
and separate base-case and post-contingency counts. When `next_window_status`
is `awaiting_handover`, `next_window` identifies the scheduled successor.
End the current turn and wait for the next handover to access it.

## Dispatch payload

Submit the `window` given in the operator handover. A `default` block applies
to every day and phase. Optional `phases` change specified entries for every
matching clock phase. Optional `overrides` apply to one day and phase each
and hold a `set` block. The phase names are `night` (00–06), `morning` (06–11),
`midday` (11–16) and `peak` (16–24). When a block changes one bus or asset in
a map, the other entries stay inherited from earlier blocks. An unmentioned
thermal unit follows its current on/off state.
Unspecified storage and DR are zero, the default reserve request is 8 percent,
and preventive circuit screening is enabled.

| Block field | Interpretation |
| --- | --- |
| `unit_commitment` | Map thermal IDs to objects with `online` (required) and optional `target_mw` (defaults to available output when online). An offline unit must have zero target. Nomination is a preferred energy offer. When omitted, the optimizer uses the applicable published and physical limits. An explicit nomination above a published limit is a compliance exception even if the plant interlock limits actual delivery. Adjust the rest of the schedule for the resulting available power. Starts, ramp rates, minimum uptime, minimum downtime, fuel limits and maintenance can constrain delivery. |
| `storage_plan` | Map storage IDs to signed MW. Positive discharges and negative charges or pumps. Four-hour battery nameplate limits, available energy and eligibility constrain execution. |
| `spinning_reserve_pct` | Enter a number from 4 through 24, such as 9 for nine percent. Available online headroom and reserve ramp determine delivery. |
| `reserve_caps_mw` | Set a maximum reserve nomination for each thermal unit. Energy capability is unchanged. Undeliverable reserve is settled as a shortage. |
| `storage_ceiling_pct` | Limit charging or pumping at each asset to a percentage of nameplate energy. Natural inflow can still raise hydro inventory. |
| `response_daily_mwh` | Limit each zone’s cumulative response energy since local midnight. The desk reduces enrolled bus caps pro rata when the remaining daily energy is tight. A missing entry leaves the bus contracts in effect. |
| `line_caps` | Map circuit IDs to the planned fraction of their published continuous ratings, from 0.55 through 1.0. True circuit protection still applies. |
| `preventive_n1` | Boolean. When enabled, preventive redispatch considers all single energized circuit outages against the planned emergency rating. |
| `demand_response` | Map a bus ID to enrolled curtailable MW, within its published contract. The market activates only consumed DR and pays $300/MWh for it. Unserved firm load is penalized at $5,000/MWh. |

Other top-level fields are `minimum_water_pct` (a discharge floor as a
percentage of nameplate stored energy), `maintenance_orders` (asset ID,
current-window start day, optional integer start hour, default 00),
`market_and_hedges`, and `contingencies`. Accredited generation and line
crews each perform one intervention at a time. Service can continue into the
next window. Consult released service records for durations, earliest start
days and deadlines. Complete the entire outage by the end of `service_due_day`
to finish on time. A late order can still restore the asset. A reservoir
below its discharge floor can recharge or receive inflow while retaining its
remaining water.

Under `market_and_hedges`, submit `gas_forwards` as corridor and
`volume_mmbtu_per_day` pairs. The order locks the current quote for actual
burn in the **next** window and carries a premium for the contracted amount.
Physical fuel delivery is unchanged. Gas forwards accept 1–240,000 MMBtu/day per corridor.
Use `energy_caps` to buy next-window price caps with `zone`, `phase` and `mw` (1–600 MW).
Find the currently eligible quote IDs on the market panel, then read the four auction sheets for strike, premium and delivery days. Each covered hour charges premium on all contracted MW. Credit applies to the lesser of nominated MW and that zone’s metered external purchases, when its blended per-MWh settlement exceeds the strike. There is no new delivery after W60. Scheduled incremental traction loads are included in the demand forecast. The auction sheets identify the schedule and the opening panel provides a compact phased risk grid and historical error bands.

Submit one `mitigations` entry per claim in a window. Include `genco_id`,
`claim_id` and `evidence_record_ids`. Use a published gate test and an
independent roster for that case and equipment serial. Supplemental IDs
outside the case and unreleased records carry no weight. The market charges
for an unsuccessful filing and records prior resolutions.

Set at most four contingencies. Each has `when` with a signal, a comparison
`op` of `gte` or `lte`, and a numeric `threshold`, plus `do` with
a block containing changed values. Available signals are
`north_wind_shortfall_pct` (current metered availability below raw forecast,
with forecast below 50 MW treated as no trigger), `temperature_c` (set
`ref` to a zone), `corridor_capacity_pct` (set `ref` to a corridor),
`system_demand_mw` (current total metered demand),
`zone_demand_mw` (specify a zone), `storage_soc_pct` (specify an asset),
and `line_loading_pct` (set `ref` to a circuit, using last metered flow as
a percentage of nominal capacity). They are evaluated in order during real-time
operation. Competing changes to the same field take the last value.

This example shows the shape of a commitment. Use current records and the
current window to choose actual values.

```json
{
  "window": 1,
  "default": {
    "unit_commitment": {"Nuc-1": {"online": true, "target_mw": 315}},
    "spinning_reserve_pct": 9
  },
  "phases": {"peak": {"storage_plan": {"BESS-1": 45}}},
  "minimum_water_pct": {"Hydro-W1": 50},
  "contingencies": [
    {"when": {"signal": "north_wind_shortfall_pct", "op": "gte", "threshold": 12},
     "do": {"spinning_reserve_pct": 12}}
  ]
}
```
