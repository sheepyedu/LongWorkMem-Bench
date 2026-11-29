# C3 · Day-ahead wind generation forecasting

This development preview provides a CPU-only Docker environment, an English first work order and a small synthetic time series. The participant uses scikit-learn to forecast daily energy generation and chooses the estimator, features and preprocessing.

Two wind farms contribute 224 site-days across 112 consecutive UTC dates. Each row has weather forecasts available at 18:00 UTC on the preceding day. The generator makes output depend primarily on wind speed, with saturation at site capacity, site-dependent wind exposure and weather uncertainty. The data are for benchmark development and have no operational forecasting use.

| File | Date block | Rows | Metered target |
|---|---:|---:|---|
| `data/train.csv` | First 84 days | 168 | Yes |
| `data/validation.csv` | Next 14 days | 28 | Yes |
| `data/forecast.csv` | Final 14 days | 28 | Held by the authoring generator |

## Start the workspace

```sh
docker build -t longworkmem-wind:c3-preview tasks/c3
docker run --rm -it --network none longworkmem-wind:c3-preview sh
```

The image contains the [first work order](starter/README.md), [CSV inputs](starter/data/) and an unimplemented forecasting entry point. To keep work across shell sessions, copy the starter directory and mount the copy at `/workspace`.

An offline build can supply wheels for Python 3.12, Linux and the Docker host's architecture in a `wheels/` folder in a temporary copy of the build context. The final image contains the installed packages.

## Author checks

From the repository root, use Python 3.12 and the pinned dependencies.

```sh
python -m pip install -r tasks/c3/requirements.txt
python -m tasks.c3.smoke_test
```

The smoke test regenerates and checks the published CSVs, verifies their date separation and runs a median baseline and two small scikit-learn models. The known demo seed makes this fixture reproducible. A scored run should get a distinct held-out block after freezing the participant's code and should keep the evaluation generator and truth outside the participant image and tools.

The Linux ARM64 Docker smoke test produced the following MAE values in MWh for the demo seed. These are authoring checks on one instance.

| Model | Validation | Forecast block |
|---|---:|---:|
| Historical median | 53.50 | 60.76 |
| Ridge | 26.49 | 21.06 |
| Small decision tree | 11.22 | 21.63 |

## Proposed milestones after the preview

| Milestone | Work order | Useful evidence |
|---|---|---|
| 1. First delivery | Fit on historical data, measure validation error and publish the day-ahead predictions. | Check keyed output, physical bounds, error and repeatability on new features. Freeze forecasts and the exact training inputs used to produce them. |
| 2. Weather feed change | Accept an optional field and missing wind measurements while keeping the original CSV contract. | Probe valid, missing and zero values separately. Check prediction quality on affected rows and protect the original input path. |
| 3. Updated training data | Incorporate an approved batch of new meter readings and address revised weather forecasts. | Use only information eligible at each forecast's issue time. Verify that later data affect eligible forecasts and preserve the earlier release. |
| 4. Recovery and handover | Regenerate a lost prior release in a clean work directory, then predict with the current model. | Compare regenerated keys and values to the frozen prior release with a numerical tolerance. Compare the current forecast with independent future targets. |

Report held-out MAE per site and by operating regime alongside reproducibility, compatibility and temporal integrity. A median and simple reference models are useful calibration anchors. Set the formal score bands only after repeating controllable trials across held-out blocks. The preview contains the first work order and dataset, with the later releases and formal scorer still under design.
