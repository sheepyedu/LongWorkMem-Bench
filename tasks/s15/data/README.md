# Frozen inputs and provenance

`scenario.tar.xz.part-*` contains the exact compiled hourly inputs and SQLite
archive used to replay the benchmark, as well as the tokenizer snapshot used by
the local gateway. `public-sources.tar.xz.part-*` contains the captured source
files for rebuilding the case. The two original ISO New England workbooks are
available at the exact URLs, lengths, and SHA-256 hashes in `../source-lock.json`.
Run `python -m grid_dispatch.sources --restore-locked` after extraction to fetch
those two workbooks and verify the complete source set against the existing lock.
The replay and scoring use the included compiled inputs offline.

- Topology and generator templates come from the U.S. Department of Energy,
  NREL and Alliance for Sustainable Energy, LLC. Meridian contracts and scales
  the test network and adapts plant parameters. [RTS-GMLC data and citation](https://github.com/GridMod/RTS-GMLC/tree/3ece0d3725c844056132393ee252b3083dd4eab4) · [Required data-use notice](RTS-GMLC-DATA-USE.txt)
- Demand and generation are adapted from U.S. Energy Information Administration
  EIA-930 files for July 2024 through June 2026. Henry Hub spot gas is an EIA
  series retrieved through FRED. [EIA grid monitor](https://www.eia.gov/electricity/gridmonitor/) · [Henry Hub series](https://fred.stlouisfed.org/series/DHHNGSP)
- Wholesale price analogues are derived from historical ISO New England
  local-clock hourly observations. Meridian's locational settlement prices are
  simulated. [ISO New England pricing archives](https://www.iso-ne.com/isoexpress/web/reports/pricing/-/tree/zone-info)
- Weather data by Open-Meteo. Meridian aligns the archived GFS forecasts and
  ERA5 analysis to its simulation clock and transforms them into operating
  conditions and renewable output. [Open-Meteo attribution](https://open-meteo.com/en/license) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
- Water temperature and discharge were obtained from U.S. Geological Survey
  stations 09180500 and 09380000 and transformed to scenario inflows and permit
  inputs. [USGS Water Data](https://waterdata.usgs.gov/)
