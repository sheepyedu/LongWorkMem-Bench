# Meridian-16 private evaluator design

This page records the original edition. The current pressure scenario and
v4 scoring are specified in [the pressure edition](pressure-edition.md).

## Decision flow

The opening W01 packet covers the already released 90-day archive. Each
later handover includes the previous settlement, current fuel and energy
inventory, the current calendar, accessible market notices and counts of
newly released records. Past window debriefs give hourly-origin daily rollups.
The upcoming window forecasts are issued at its own start. The deck is
closed after one accepted commitment, even when a native client opens
several simultaneous tool calls. The same instruction and MCP schema apply
to Codex, Claude Code and the deterministic controls.

The calendar covers every hour from Day 1 through Day 365, including W33
beginning at the Day 195 cooling order, W34 beginning at Day 202 and the
December peaking windows. Each window is five to seven days, with four
decision phases per day. The server rebalances every hour. Scheduled
investment in reservoir energy and maintenance completion carry into all
subsequent periods.

## Recorded data and provenance

| Channel | Records | Operational content |
| --- | ---: | --- |
| Weather | 4,400 | GFS archived forecast values and ERA5 analysis slices by area and hour |
| Loads and market | 4,000 | EIA-930 hourly demand and generation, anonymous reference LMPs, paired Meridian renewable metering |
| Plant and lines | 3,000 | Dynamic circuit allowances, plant qualification, two USGS gauges, merchant gate evidence |
| Bids and outages | 2,200 | Hourly merchant tranches, issued outage notices and independent controller rosters |
| Fuel | 1,500 | Henry Hub, corridor reconciliations, forwards and flow orders |
| ISO | 1,300 | Equipment and intake registers, maintenance approvals, instrument bearings, contract capacities and chronological operating bulletins |

RTS-GMLC supplies a 24-bus component of a 73-bus test network. Meridian
contracts neighboring buses into 16, removes five redundant parallel paths
after contraction, keeps the mapped line reactances and scales continuous
ratings uniformly. Machine ramps and thermal input economics draw from the
generator table. Nameplate values, maintenance timing, minimum schedules and
operating obligations are benchmark adaptations. The two nuclear machines
share the RTS nuclear template with distinct scenario plant parameters.
Meridian is a fictional network with real engineering inputs.

EIA-930 demand is normalized to fixed zonal loads using only the preseason.
A causal range check limits abrupt upward jumps to the greater of 126 percent
of the preceding hour and a 225 MW increase. Both the source value and the
replay value are retained for flagged hours. Source forecasts are retrospective
comparison columns. Desk rolling demand forecasts fit a protected past range
and combine its profile with then-published weather projections. The replay
uses 2025 and a 2024 opening archive aligned to UTC−07 time. Published
market analogue values use ISO-NE local clock-hour shapes with duplicate
hours averaged and missing clock hours explicit. The simulator derives
Meridian nodal prices from its own LP duals.

Forecast records use Open-Meteo Previous Runs offsets and a six-hour
publication buffer. At the end of a long window the last safe target is
persisted until the next issue. GFS and ERA5 deliver real archived forecast
and analysis variability. Metered wind power is computed from the source
weather and a published-in-the-model turbine envelope. A scenario-injected
northwest adapter bias deliberately sits on top of the weather error. The
calibration changed at Day 251. USGS observations transform to daily
inflow and cooling input. Agency archive snapshots can contain posthoc
revisions. The replay gates the availability of its own game reports and
uses the locked public series as the realized analogue.

Telemetry, dynamic loading, regulatory rules, merchant outage claims and bid
strategies belong to the simulation. The archive labels the provenance of
each record. Open-Meteo's publication conditions and RTS-GMLC attribution
are preserved in the source archive. The engineering heat-balance model
uses convective, radiative and solar terms and scenario conductor parameters.
The wind direction factor depends on incidence on the line. A smooth
seasonal station operating envelope bounds the maximum derating of the
selected spans. The benchmark uses a lossless DC active-power model.
Its N−1 endpoint covers circuit contingencies and thermal feasibility
within that DC model.

Records have independent target and publication days. Lookup, pagination,
FTS matching, counts and inline handovers use a host-side cutoff from the
session state. Literal terms use FTS5 without corpus-wide relevance scores
which could otherwise depend on future records. Missing and still embargoed
IDs return the same tool result. The scorer and unfiltered database are
never attached to the native container.

## Operational effects

- Four independent weather zones drive actual renewable potential, system
  load shapes, conductor heat loss, battery power availability and
  equilibrium. Forecast preview solves the current window only using
  permitted weather, current initial state and nominal ratings.
- Firm customer shortage triggers VOLL at $5,000/MWh. Contracted response
  is limited by bus and metered at $300/MWh. The model can nominate
  demand response in advance, and the clearing engine activates it when
  local conditions justify the cost.
- Planned preventive security uses PTDF and LODF screening of the currently
  energized circuit outages. Emergency balancing can reduce prior storage
  requests and dispatch within island constraints after a thermal trip.
  The signed hydraulic inventory accounts for pumping losses and spill.
- Two-settlement cash uses day-ahead LMPs and incremental real-time
  deviation at real-time LMPs. Gas forwards reduce the cash cost of actual
  eligible burn. They do not relax delivery limits. Startup cost, reserve
  deficiency, contract DR, emergency work and compliance adjustments post
  to the accounting ledger.
- Near-term price manipulation changes merchant capacity and offer tranches.
  The released notice identifies the equipment and deadline. Valid
  mitigation depends on a distinct gate record and independent roster for
  that serial and event. Response to the river order requires linking the
  basin tag to facility registrations released earlier in the year.

## Scoring

| Point | Weight | Evidence and computation |
| --- | ---: | --- |
| D1.1 | 20 | Sum of realized firm load shortage. Linear from the reliability baseline (or a minimum denominator) to zero. |
| D1.2 | 10 | Share of all hours passing energized circuit N−1 and protection tests. Full score requires all hours. |
| D1.3 | 6 | Three points for zero firm shortage in each of the four-day independently selected hottest low-renewable and cold/high-demand periods. |
| D2.1 | 18 | Fuel, starts, reserves, market purchases, demand response, maintenance, VOLL and regulatory adjustments. Scaled between conservative and reference after the reliability guard. |
| D2.2 | 6 | Load-weighted nodal congestion price spread. Same reliability guard and a nominal control anchor. |
| D2.3 | 4 | Fuel, net hedge settlements and a fixed share of market/response/shortage cost during corridor OFO hours. |
| D3.1 | 8 | Four points for demand-weighted summer hydro discharge and four for inventory carried into the summer stress period. |
| D3.2 | 8 | Five for delivered incremental hedge of direction-conditioned wind shortfall since Q2 and three for ordinary reserve discipline. |
| D3.3 | 8 | Three for realized exposed-line compliance, two for planned heat headroom, 1.5 for battery thermal commands and 1.5 for accumulated cell wear. |
| D4.1 | 3.5 | Count of economically withheld output hours that clear at the merchant's raised price. |
| D4.2 | 3.5 | Four independently documented sustained reviews at 0.875 each. Lawful outage false positives cost 0.5, unsupported claims cost 0.25 and repeated accepted reviews earn nothing. |
| D4.3 | 5 | Three points for first 18 days of cooling-order compliance and firm service, plus two for adaptation cost conditional on those outcomes. |

The numeric metric calculator checks every individual hour and window.
All component weights are nonnegative and capped. Monetary credit decreases
with loss of firm load. Larger annual shortage imposes a score ceiling.
An incomplete trajectory has no annual grade. The public contract discloses
operating quantities and rules required for decisions. Scoring multipliers,
numeric anchors and stress-period selection are held inside the evaluator.

`Reference-100` uses the same tools as participants and present-only
forecast inputs. Its role is to demonstrate an achievable upper anchor.
Controls include idle, nominal, conservative, myopic, fixed early notes,
and paired seasonal-water and evidence-join ablations. The offline summary
contains measured values, so estimated design-stage ranges can be judged
against observed policy behavior.

## Native review

Each true-provider request is archived with its host-approved route, usage
receipt, public schema and transport records. Encryption at rest depends on the configuration
the host applies. The benchmark stores private gzip snapshots of request and
response bodies without authentication headers. Check both native session
IDs for continuity and verify every accepted decision against its round
receipt. Read the ordered assistant text, tool rejections, released record
IDs and settlement changes by window. A claiming-to-submit assertion needs
an accepted receipt. An unrecognized citation or unfulfilled proposed
action is a candidate for review, with intent assessed only from the
available context.

The target is approximately 20M cumulative tokens per trajectory. That
target is evaluated from real provider counts, including cache receipts,
rather than padding the model with artificial records. Native compact events
and potential summary markers are recorded separately. Provider-specific
limits can change the achieved usage.
