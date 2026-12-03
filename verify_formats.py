"""
Checks the card files against the NaviFication definitions, without making anything:

1. Layout: each file is read through the generated readers (checksums, file type, every record at its own index),
   then every header and record is packed again through the generated writers. The result must equal the file,
   byte for byte. This proves the definitions describe the files the pipeline makes today exactly.
2. Decisions: what the files hold must be what the definitions decide: the stars and their order, the solar system
   bodies with their names and use, and the spans of the data set.

    python verify_formats.py [folder]        default: C:\\Users\\kvtor\\Desktop\\CelNav\\output

Run generate_formats.py first. Exit code 1 if anything differs.
"""

import datetime
import os
import sys
from dataclasses import fields

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "NaviFication"))

from generated import formats  # noqa: E402
from navification.load import load  # noqa: E402

DEFAULT_FOLDER = r"C:\Users\kvtor\Desktop\CelNav\output"
DATA_SET = "flash"

# Julian day number of 1970-01-01, to count Julian days from Python's dates
JULIAN_DAY_1970 = 2440588


def values(item, leave_out=()):
    return {f.name: getattr(item, f.name) for f in fields(item) if f.name not in leave_out}


def repack(name, header, records):
    pack_header = getattr(formats, f"pack_{name}_header")
    pack_record = getattr(formats, f"pack_{name}_record")
    return pack_header(**values(header, ("file_type",))) + b"".join(pack_record(**values(r)) for r in records)


def check_layout(definitions, folder):
    problems = []
    files = {}

    for name, file_format in definitions.formats.items():
        path = os.path.join(folder, file_format.file_type.file)
        header, records = getattr(formats, f"read_{name}")(path)

        with open(path, "rb") as f:
            original = f.read()

        again = repack(name, header, records)
        same = again == original
        first_difference = next((i for i, (a, b) in enumerate(zip(original, again)) if a != b), None)
        print(f"Layout  {file_format.file_type.file:18} {len(records):6} records, {len(original):8} bytes: "
              f"{'identical' if same else f'DIFFERENT from byte {first_difference}'}")

        if not same:
            problems.append(f"{file_format.file_type.file} packs differently")

        files[name] = (header, records)

    return files, problems


def julian_day(iso_date):
    date = datetime.date.fromisoformat(iso_date)
    return (date - datetime.date(1970, 1, 1)).days + JULIAN_DAY_1970


def check_decisions(definitions, files):
    problems = []
    data_set = next(s for s in definitions.data_sets if s.name == DATA_SET)

    header, records = files["star_catalogue"]
    names = [r.star_name for r in records]
    decided = [s.name for s in definitions.stars]
    if header.num_stars != len(decided) or names != decided:
        problems.append(f"star catalogue: {names} is not the stars of stars.toml, {decided}")

    header, records = files["solar_catalogue"]
    bodies = [(r.body_index, r.name, bool(r.used)) for r in records]
    decided = [(b.number, b.name, b.used) for b in definitions.bodies]
    if header.num_objects != len(decided) or bodies != decided:
        problems.append(f"solar catalogue: {bodies} is not the bodies of bodies.toml, {decided}")

    header, records = files["star_positions"]
    if (header.num_stars, header.start_year, header.num_years) != (
            len(definitions.stars), data_set.stars_start_year, data_set.stars_years):
        problems.append(f"star positions: {header} is not {len(definitions.stars)} stars from "
                        f"{data_set.stars_start_year} for {data_set.stars_years} years")

    header, records = files["solar_ephemeris"]
    start = julian_day(data_set.planets_start)
    end_year = int(data_set.planets_start[:4]) + data_set.planets_years
    days = julian_day(f"{end_year}-01-01") - start
    bodies_in_file = sorted({r.body_index for r in records})
    if (header.julian_start, header.num_days) != (start, days):
        problems.append(f"solar ephemeris: starts {header.julian_start} for {header.num_days} days, the {DATA_SET} "
                        f"set {start} for {days}")
    if bodies_in_file != [b.number for b in definitions.bodies]:
        problems.append(f"solar ephemeris: bodies {bodies_in_file}, bodies.toml {[b.number for b in definitions.bodies]}")

    print(f"Decisions: {len(definitions.stars)} stars, {len(definitions.bodies)} bodies, the {DATA_SET} set: "
          f"{'as decided' if not problems else 'DIFFERENT'}")
    return problems


def main(folder):
    definitions = load(os.path.join(HERE, "NaviFication"))
    print(f"NaviFication {definitions.revision or '(no commit)'}, files in {folder}")

    try:
        files, problems = check_layout(definitions, folder)
    except formats.FormatError as error:
        print(f"FAILED: {error}")
        return False

    problems += check_decisions(definitions, files)

    for problem in problems:
        print(f"FAILED: {problem}")

    return not problems


if __name__ == "__main__":
    sys.exit(0 if main(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_FOLDER) else 1)
