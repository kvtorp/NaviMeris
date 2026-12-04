"""
Checks the card files of a data set, without making anything. navimeris.py runs it on every set it makes.

1. Layout: every file is read through the generated readers (checksums, file type, every record at its own index),
   then packed again through the generated writers. The result must equal the file, byte for byte.
2. Decisions: what the files hold must be what the definitions decide: the stars and their order, the solar system
   bodies with their names and use, and the spans of the data set.
3. Accuracy: the Chebyshev series, with the coefficients as the device reads them, must follow the kernel within
   1e-7 of each body's distance, at 17 points across every day, the nodes and the points between them.
4. Copies: every further copy of the set (FOLDER/2, FOLDER/3 ...) read through the readers, and equal to the first.

    python verify.py SET [FOLDER]        FOLDER defaults to output/SET in the project
"""

import os
import sys

import numpy as np
from numpy.polynomial import chebyshev as series

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "NaviFication"))

import generate_formats  # noqa: E402
from navification.fetch import source_path  # noqa: E402
from navification.load import load  # noqa: E402

# The largest error of the solar system's series, as a part of the body's distance from the segment's centre
MOST_RELATIVE_ERROR = 1e-7

# Where in each day the series is compared with the kernel: from noon to noon, on [-1, 1], nodes and between them
POINTS = np.linspace(-1.0, 1.0, 17)


def check_layout(layouts, folder):
    from cardfiles import values

    problems = []
    files = {}

    for name, layout in layouts.items():
        path = os.path.join(folder, layout.file)
        header, records = layout.read(path)

        with open(path, "rb") as f:
            original = f.read()

        again = layout.pack_header(**values(header, ("file_type",))) + b"".join(
            layout.pack_record(**values(r)) for r in records)
        print(f"Layout    {layout.file:18} {len(records):6} records, {len(original):8} bytes: "
              f"{'identical' if again == original else 'DIFFERENT'}")

        if again != original:
            problems.append(f"{layout.file} packs differently")

        files[name] = (header, records)

    return files, problems


def check_decisions(definitions, data_set, files):
    from planets import span

    problems = []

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
    decided = (len(definitions.stars), data_set.stars_start_year, data_set.stars_years)
    if (header.num_stars, header.start_year, header.num_years) != decided:
        problems.append(f"star positions: {header} is not {decided[0]} stars from {decided[1]} for {decided[2]} years")

    header, records = files["solar_ephemeris"]
    first_day, days = span(data_set)
    if (header.julian_start, header.num_days) != (first_day, days):
        problems.append(f"solar ephemeris: starts {header.julian_start} for {header.num_days} days, the "
                        f"{data_set.name} set {first_day} for {days}")
    if sorted({r.body_index for r in records}) != [b.number for b in definitions.bodies]:
        problems.append("solar ephemeris: the bodies are not those of bodies.toml")

    print(f"Decisions {len(definitions.stars)} stars, {len(definitions.bodies)} bodies, the {data_set.name} set: "
          f"{'as decided' if not problems else 'DIFFERENT'}")
    return problems


def check_accuracy(definitions, files, kernel):
    from planets import TT_MINUS_UTC_DAYS, segment

    problems = []
    header, records = files["solar_ephemeris"]

    for body in definitions.bodies:
        day_records = [r for r in records if r.body_index == body.number]
        days = np.array([r.day_offset for r in day_records])
        coefficients = np.array([r.coefficient for r in day_records])         # days x axis x coefficient
        times = header.julian_start + days[:, None] + TT_MINUS_UTC_DAYS + 0.5 * (POINTS[None, :] + 1.0)

        body_segment = segment(kernel, body, header.julian_start, header.julian_start + header.num_days)
        truth = body_segment.compute(times.ravel()).reshape(3, len(days), len(POINTS))
        fitted = np.stack([series.chebval(POINTS, coefficients[:, axis, :].T) for axis in range(3)])
        error = np.linalg.norm(fitted - truth, axis=0)
        relative = error / np.linalg.norm(truth, axis=0)
        worst = np.unravel_index(np.argmax(relative), relative.shape)

        print(f"Accuracy  {body.name:8} at most {relative[worst]:.1e} of its distance, {error[worst]:.3f} km "
              f"(day {days[worst[0]]})")

        if relative[worst] > MOST_RELATIVE_ERROR:
            problems.append(f"{body.name}: the series is off by {relative[worst]:.1e} of its distance on day "
                            f"{days[worst[0]]}, more than {MOST_RELATIVE_ERROR:.0e}")

    return problems


def check_copies(layouts, folders):
    """Every further copy read through the generated readers, and equal to the first, byte for byte."""
    from generated.formats import FormatError

    problems = []

    for folder in folders[1:]:
        problems_before = len(problems)

        for layout in layouts.values():
            path = os.path.join(folder, layout.file)

            try:
                layout.read(path)
            except (FormatError, OSError) as error:
                problems.append(f"{path}: {error}")
                continue

            with open(path, "rb") as copy, open(os.path.join(folders[0], layout.file), "rb") as first:
                if copy.read() != first.read():
                    problems.append(f"{path} differs from the first copy")

        print(f"Copy      {folder}: {'as the first' if len(problems) == problems_before else 'DIFFERENT'}")

    return problems


def check(definitions, data_set, folder, kernel):
    """
    Checks the card files of the data set in folder: the first copy fully, the others against it. True if all is
    well; every problem is printed.
    """
    from cardfiles import copy_folders
    from generated.formats import LAYOUTS, FormatError

    folders = copy_folders(folder, data_set.copies)

    try:
        files, problems = check_layout(LAYOUTS, folders[0])
        problems += check_copies(LAYOUTS, folders)
    except (FormatError, OSError) as error:
        print(f"FAILED: {error}")
        return False

    problems += check_decisions(definitions, data_set, files)
    problems += check_accuracy(definitions, files, kernel)

    for problem in problems:
        print(f"FAILED: {problem}")

    return not problems


def main(arguments):
    from jplephem.spk import SPK

    if len(arguments) not in (1, 2):
        print(__doc__)
        return 2

    if not generate_formats.main():
        return 1

    definitions = load(os.path.join(HERE, "NaviFication"))
    data_set = next((s for s in definitions.data_sets if s.name == arguments[0]), None)

    if data_set is None:
        print(f"No data set {arguments[0]!r}; generation.toml has {', '.join(s.name for s in definitions.data_sets)}")
        return 2

    folder = arguments[1] if len(arguments) > 1 else os.path.join(HERE, "output", data_set.name)

    with SPK.open(source_path(definitions.kernel, definitions)) as kernel:
        return 0 if check(definitions, data_set, folder, kernel) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
