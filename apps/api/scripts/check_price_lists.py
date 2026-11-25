"""Check a private collection of manufacturer price lists against its documents."""

import argparse
import sys
from pathlib import Path

from app.ingestion import price_lists


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dir", type=Path, required=True, help="The collection folder."
    )
    parser.add_argument("--brand", help="Check one brand folder only.")
    args = parser.parse_args(argv)
    try:
        brands, errors = price_lists.check_collection(args.dir)
    except price_lists.PriceListError as error:
        print(f"Price-list check failed: {error}", file=sys.stderr)
        return 1
    if args.brand:
        brands = {k: v for k, v in brands.items() if k == args.brand}
        errors = [e for e in errors if e.startswith(f"{args.brand}/")]
        if not brands:
            errors.append(f"{args.brand}: no such brand folder with a manifest")
    for name, brand in brands.items():
        models = sorted({row.model for row in brand.get("rows", [])})
        print(
            f"{name}: {len(brand.get('documents', {}))} documents, "
            f"{len(brand.get('rows', []))} price rows, "
            f"{len(brand.get('facts', []))} fact rows; models with a price: "
            f"{', '.join(models) or 'none'}"
        )
    for error in errors:
        print(error, file=sys.stderr)
    print(f"{len(errors)} errors")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
