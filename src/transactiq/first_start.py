"""Gets everything ready for the app, skipping whatever is already there."""

from pathlib import Path

from transactiq import load_data, train
from transactiq.model import MODEL_DIR
from transactiq.simulator import generate

DATA = Path("data/simulated")


def main() -> None:
    if not (DATA / "labels.csv").exists():
        print("1/3 Making the simulated data", flush=True)
        generate.main([])
    if not (MODEL_DIR / "about.json").exists():
        print("2/3 Training the model", flush=True)
        train.main(["--other-seeds"])
    print("3/3 Loading the database", flush=True)
    load_data.main([])


if __name__ == "__main__":
    main()
