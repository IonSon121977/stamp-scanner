"""import_wantlist.py -- turn the owner's Excel list into data/wantlist/<country>.csv.

    python scripts/import_wantlist.py LIST.xls --country Romania

The CSV of that country is replaced completely: do not use it for romania.csv, which has corrections and rows the Excel does not have. Rows that cannot be used are printed with the
reason. (The sample list has no country inside, so the country is given here; when the real
files carry it, the importer will read it from the file.)
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sslib.core import DATA_DIR  # noqa: E402
from sslib.wantlist import import_excel, write_csv  # noqa: E402


def csv_path(country: str):
    return DATA_DIR / "wantlist" / (country.strip().lower().replace(" ", "_") + ".csv")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("excel")
    ap.add_argument("--country", required=True)
    ap.add_argument("--out", help="output file (default data/wantlist/<country>.csv)")
    a = ap.parse_args(argv)
    entries, skipped = import_excel(a.excel, a.country)
    out = a.out or csv_path(a.country)
    write_csv(entries, out)
    by_source = {}
    for e in entries:
        by_source[e.max_source] = by_source.get(e.max_source, 0) + 1
    print(f"{len(entries)} sets written to {out}  (max price from: {by_source})")
    print(f"{len(skipped)} rows skipped:")
    for sheet, row, reason, text in skipped:
        print(f"  {sheet} row {row}: {reason} - {text}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
