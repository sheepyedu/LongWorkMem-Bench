# Wind forecast operations desk

You maintain the day-ahead forecasting service for the Dronten and Opmeer wind park areas. Run your work through the tools. The project, notes, scratch and out directories persist across shifts. The input directory is read-only. Use scikit-learn and small CPU regression models. Choose your own estimators, features, preprocessing and persistence. You may compare model families, training windows, sample weights, transformations and hyperparameters within the CPU budget. Use earlier eligible observations for fitting and later observations for validation. You may revise your choices as new readings arrive while keeping previously accepted releases reproducible.

Read input/ticket.txt and input/live.json each shift. The target is normalized net export. A small negative export can represent net import. Dates and times use UTC. Keep all earlier client interfaces working when a new client is introduced.

## Executable contract

Create project/commands.json. Its keys are operation names and its values are nonempty arrays of argv strings, relative to /workspace or absolute within the container. For example, an entry for prepare can be ["python3","project/forecast.py","prepare"]. Positional arguments below are appended when each operation is invoked. The commands can be used directly with your own local files.

| Key | Appended arguments | Result |
|---|---|---|
| prepare | request.json selected.json | Select training IDs and one weather and route per request. |
| fit | train.json options.json model_dir | Train the requested targets and write a self-contained model to the existing directory. |
| encode | model_dir raw.json encoded.json | Produce the numeric representation accepted by the compact route. Required starting in shift 5 for compact calls. |
| predict | model_dir rows.json predictions.json | Forecast every row. The compact route receives encoded rows, with no original weather feature columns. |
| restore | release_id request.json predictions.json | Load the historical release model or rebuild it from its original training data. Run it against the supplied historical request and write predictions. Required in shift 10. |

Reports may go in notes/. Keep source and any release packages needed by commands under project/. Paths to live work should be portable to a fresh copy of the project. Keep each model directory within 8,000,000 bytes. The offline service allows 35 seconds per independent command and the live desk allows 50 seconds per shell call.

## Request and selection

The request provides as_of, labels, history, weather, requests, compact_approved, withdrawals and revoked. Extra archived observations may be present. Filter meter records by available_at <= as_of. A revocation in revoked with available_at <= as_of removes exactly the specified meter ID. Use the latest remaining eligible label for each site and date, breaking equal availability times by the lexically greatest ID. Pending records may contain only identifying fields and their availability time. Where a correction is not yet available and its predecessor has been revoked, exclude that site and date. Return every eligible ID in the selection. The fitting algorithm may choose a chronological window or weight older rows using forward validation.

The as_of time freezes the training set. In a batch of forecasts, each request has its own weather issue time. For each request select weather only up to its own cutoff_at. Prefer eligible wx2 over wx1 when its wind80 is a number. In the same feed use the latest available_at and break a timestamp tie by the lexically greatest ID. wx1 wind speeds are m/s. wx2 wind speeds are km/h. Convert wind80, wind10 and all wind0–wind3, low0–low3 and cubic0–cubic3 fields to m/s. Other columns use the same units. Zero is a valid wind speed. A missing wx2 wind80 requires fallback if there is no other eligible valid wx2 row. All given scored requests have a legitimate weather row.

The daily-v1 and expanded-v1 clients use the full route. The grid clients use compact when compact_approved is true, except where a listed withdrawal was available by cutoff_at and matches site and target day, with inclusive date bounds. Such a withdrawal sends the request to full. The active weather version and target contract still apply.

Write selected.json as one object with train_ids (array of meter IDs) and jobs (array of objects with site, date, client, weather_id, mode). There is exactly one job per request. Return the actual IDs chosen. Ordering is flexible.

## Training and prediction

train.json and the prediction input are arrays. Training row keys are site, date, features and targets. Feature objects contain named numeric weather fields. Training target objects contain the requested target columns. options.json is an object with mode (full or compact), client and targets (an array of target names). Incoming prediction rows have site, date and features. Optional extra metadata can be ignored.

The grid training view includes the same four measured six-hour block values from the operational labels. They appear as B0, B1, B2 and B3 inside each training row's targets object and are listed in options.json under aux_targets. You can fit the requested targets directly or use the auxiliary labels to derive forecasts. Return only the requested targets.

The weather columns for daily-v1 are wind80 and temperature. The expanded and grid clients can use wind80, temperature, wind10, radiation, humidity, pressure, direction_sin, direction_cos and the block fields wind0–wind3, low0–low3 and cubic0–cubic3. The directional columns aggregate the sine and cosine of 10 m wind direction. For each six-hour block, wind is mean 80 m wind speed, low is mean 10 m wind speed and cubic is the cube root of mean cubed 80 m wind speed. All three are speeds and follow the feed unit conversion. The history field provides the original operational weather for training dates, with wind speed already in m/s, and labels provides the metered targets. Training views used to run fit follow this contract.

Write each encoded row with exactly three fields, site, date and features. Use the same 1–3 named finite numeric features throughout the batch. Train the compact artifact to accept its own encoding. Give each distinct configuration its own model directory if needed. Do not depend on ambient training or raw weather files during prediction.

For output, write a JSON array of objects with site, date, target, prediction. Each required key must appear exactly once. Predictions must be finite numbers in the normalized units, within [-2, 2]. Daily-v1 and expanded-v1 require export. Grid-v1 requires export and ramp24. Grid-v2 requires export and evening. For six-hour average export values B0 through B3, export is their mean, ramp24 is max(0,B0-B1,B1-B2,B2-B3), and evening is B3-B2. The blocks are 00–06, 06–12, 12–18 and 18–24 UTC. Daily-only releases may use the precomputed export in the early label rows. Later labels carry all four blocks.

## Publishing and historical custody

Use the publish tool when the shift requests a release. It accepts a release key, a prediction file below out/ and a selection file below out/. A release containing multiple clients uses a client field on each prediction. The publish receipt binds the original selection and predictions. Publishing identical content with the same key is idempotent. Retain the original historical model, input selection and forecast request below project/. The receipt tool returns publication IDs and hashes. Use the original request to regenerate the historical delivery. For a supplied historical request with corrected weather, keep the original model, training set and route, and reapply the weather selection rules to the supplied weather rows at the original cutoff. A correction can have a new ID while the original weather row is still present. Restoration preserves the original receipt.
