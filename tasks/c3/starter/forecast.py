"""Command-line entry point for day-ahead wind generation forecasts."""

import argparse
from pathlib import Path


def forecast(train_path: Path, input_path: Path, output_path: Path) -> None:
    """Fit on labeled history and write one prediction per requested site-day."""
    raise NotImplementedError("Implement the forecast using scikit-learn.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train", required=True, type=Path)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    forecast(args.train, args.input, args.output)
