"""Join a private collection of manufacturer price lists to an open-data car bundle."""

import argparse
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from app.ingestion import price_lists

BUNDLE, REPORT = "prices.catalog-v2.json", "prices.report.json"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dir", type=Path, required=True, help="The collection folder."
    )
    parser.add_argument(
        "--cars",
        type=Path,
        required=True,
        help="cars.catalog-v2.json of an open-data run next to the collection folder.",
    )
    args = parser.parse_args(argv)
    try:
        if args.cars.resolve().parent.parent != args.dir.resolve().parent:
            raise price_lists.PriceListError(
                "Keep the open-data run next to the collection: evidence paths are "
                "relative to their common folder."
            )
        brands, errors = price_lists.check_collection(args.dir)
        if errors:
            for error in errors:
                print(error, file=sys.stderr)
            raise price_lists.PriceListError(
                f"{len(errors)} rows or documents fail the check; nothing was written."
            )
        cars = json.loads(args.cars.read_text())
        bundle, report = price_lists.price_bundle(cars, brands, args.dir.resolve().name)
    except (price_lists.PriceListError, ValidationError, OSError, ValueError) as error:
        print(f"Price bundle failed: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    (args.dir / REPORT).write_text(
        json.dumps(report, indent=1, ensure_ascii=False) + "\n"
    )
    if bundle is None:
        (args.dir / BUNDLE).unlink(missing_ok=True)
    else:
        (args.dir / BUNDLE).write_text(
            json.dumps(bundle, indent=1, ensure_ascii=False) + "\n"
        )
    summary = report["summary"]
    print(
        f"{summary['priced']} of {summary['variants']} variants have a list price "
        f"({summary['at_registered_power']} at the registered power, "
        f"{summary['substitutes']} substitutes), "
        f"from {len(summary['sources'])} manufacturer sources"
    )
    for reason, count in summary["by_reason"].items():
        print(f"{reason}: {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
