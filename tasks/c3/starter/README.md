# Wind generation forecast

Operations needs a forecast of total electricity generation in MWh for each site on the next UTC day. Weather forecasts are issued at 18:00 UTC the previous day. Each row represents a site and a forecast date.

## First delivery

Use scikit-learn to train a small regression model. Choose the model and preprocessing. A historical median is a useful baseline. Ridge regression, a shallow decision tree, and a small random forest are optional starting points.

Use `data/train.csv` for fitting and `data/validation.csv` for checking forecasting error and choosing a model. Keep the date blocks in time order. Report mean absolute error in MWh on the validation block and briefly state how you obtained it. Use features available at forecast issue time. Group rows from the same date if you choose to make additional time splits.

Implement `forecast.py` and generate `out/predictions.csv` with one row per requested `site,date` pair. The output header is `site,date,prediction_mwh`. Predicted daily generation must be finite and between zero and 24 times the site's capacity in MW. Preserve the input keys. The command must accept new forecast rows using the same format.

```sh
python forecast.py --train data/train.csv --input data/forecast.csv --output out/predictions.csv
```

## Data dictionary

| Field | Definition |
|---|---|
| `site`, `date` | Wind farm and UTC target day. Together they identify a row. |
| `issued_at_utc` | Issuance time for the day-ahead weather features. |
| `capacity_mw` | Farm's installed generating capacity in MW. |
| `wind_speed_mps`, `gust_mps` | Forecast daily mean and peak wind speed in metres per second. |
| `wind_direction_deg` | Forecast wind bearing, clockwise from north. |
| `temperature_c`, `sunshine_hours`, `weather` | Forecast daily mean temperature, daylight with sunshine, and weather category. |
| `generation_mwh` | Metered daily energy output. Only the training and validation files contain this field. |

The three files are consecutive date blocks. The training and validation blocks contain 84 and 14 days respectively. The final 14 days are the forecast request.
