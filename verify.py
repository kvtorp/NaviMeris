"""
Checks the card files of a data set, without making anything. navimeris.py runs it on every set it makes.

1. Layout: every file is read through the generated readers (checksums, file type, every record at its own index),
   then packed again through the generated writers. The result must equal the file, byte for byte.
2. Decisions: what the files hold must be what the definitions decide: the stars and their order, the solar system
   bodies with their names and use, the spans of the data set, and the eclipses in order within theirs.
3. Accuracy: the Chebyshev series, with the coefficients as the device reads them, must follow the kernel within
   checks.series_accuracy (generation.toml) of each body's distance, at 17 points across every day, the nodes and the
   points between them.
4. Joins: where one day's series ends and the next day's begins, the two must meet within twice that; and each star's
   yearly directions must be smooth, their fourth difference within checks.star_smoothness. A record that is sound and
   at its own index but holds another day or year breaks them, and so does a fault of the making.
5. Eclipses: a second before each the moon has more light than decided (decisions/eclipses.toml) and a second after it
   less, or the other way about when it comes back: every record is the moment it says, of the moon it says, and its maps of
   the moons are right.
6. Copies: every further copy of the set (FOLDER/2, FOLDER/3 ...) read through the readers, and equal to the first;
   every header copy (FOLDER/headers/1 ...) the header of the first, byte for byte, and nothing more.
7. Collections (decisions/collections.toml), on the sets that carry them, through the same checks of layout and
   copies, then: the header's counts, every waypoint at its slot with the next number, a collection's provenance, not
   deleted, inside the area, its location vector the device's for its latitude and longitude, its location hash the
   model's, its name not empty and unique as the index sees it, and all of them what the snapshot kept beside the set
   gives, made again from it (FOLDER/sources). Its name index: what the waypoints give, built again as the device
   builds it, and every name and WP<number> found at its slot.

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

ARCSECONDS = 180 / np.pi * 3600

# The fourth difference: five years of a star, the middle one weighted most
FOURTH_DIFFERENCE = (1, -4, 6, -4, 1)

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
    from generated.formats import JUPITER_ECLIPSES_MOON_BITS, JUPITER_ECLIPSES_REAPPEARS_BIT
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
    if len(records) != header.num_stars * header.num_years:
        problems.append(f"star positions: {len(records)} records, the header's {header.num_stars} stars for "
                        f"{header.num_years} years make {header.num_stars * header.num_years}")

    header, records = files["solar_ephemeris"]
    first_day, days = span(data_set)
    if (header.julian_start, header.num_days) != (first_day, days):
        problems.append(f"solar ephemeris: starts {header.julian_start} for {header.num_days} days, the "
                        f"{data_set.name} set {first_day} for {days}")
    if sorted({r.body_index for r in records}) != [b.number for b in definitions.bodies]:
        problems.append("solar ephemeris: the bodies are not those of bodies.toml")
    if len(records) != len(definitions.bodies) * header.num_days:
        problems.append(f"solar ephemeris: {len(records)} records, {len(definitions.bodies)} bodies for the header's "
                        f"{header.num_days} days make {len(definitions.bodies) * header.num_days}")

    header, records = files["jupiter_eclipses"]
    if (header.julian_start, header.num_days) != (first_day, days):
        problems.append(f"eclipses: from {header.julian_start} for {header.num_days} days, the {data_set.name} set "
                        f"{first_day} for {days}")
    if len(records) != header.num_events:
        problems.append(f"eclipses: {len(records)} records, the header's count is {header.num_events}")
    dates = [r.julian_date for r in records]
    if dates != sorted(dates) or (dates and not first_day <= dates[0] <= dates[-1] < first_day + days):
        problems.append("eclipses: the dates are not in order, within the span")
    moons = {m.number for m in definitions.eclipses.moons}
    if not all(r.event & JUPITER_ECLIPSES_MOON_BITS in moons
               and not r.event & ~(JUPITER_ECLIPSES_MOON_BITS | JUPITER_ECLIPSES_REAPPEARS_BIT) for r in records):
        problems.append("eclipses: an event is of no moon of eclipses.toml")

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

        if relative[worst] > definitions.checks.series_accuracy:
            problems.append(f"{body.name}: the series is off by {relative[worst]:.1e} of its distance on day "
                            f"{days[worst[0]]}, more than {definitions.checks.series_accuracy:.0e}")

    return problems


def check_eclipses(decisions, files, kernel, moons_kernel):
    from eclipses import Jupiter
    from generated.formats import JUPITER_ECLIPSES_MOON_BITS, JUPITER_ECLIPSES_REAPPEARS_BIT

    header, records = files["jupiter_eclipses"]
    jupiter = Jupiter(decisions, kernel, moons_kernel, header.julian_start - 2, header.julian_start + header.num_days + 2)
    second = 1 / 86400
    problems = []

    for moon in decisions.moons:
        mine = [r for r in records if r.event & JUPITER_ECLIPSES_MOON_BITS == moon.number]
        left = jupiter.left(moon.number, np.array([r.julian_date for r in mine]))
        back = np.array([bool(r.event & JUPITER_ECLIPSES_REAPPEARS_BIT) for r in mine], dtype=bool)
        dark_before = jupiter.dark(moon.number, left - second)
        dark_after = jupiter.dark(moon.number, left + second)
        maps = jupiter.maps(moon.number, left, back)
        wrong = np.flatnonzero((dark_before != back) | (dark_after == back) |
                               np.array([(r.before, r.after) != pair for r, pair in zip(mine, maps)], dtype=bool))

        print(f"Eclipses  {moon.name:8} {len(mine)}: {'as calculated' if not len(wrong) else 'DIFFERENT'}")
        problems += [f"eclipses: record {mine[n].order}, {moon.name}, is not as it says" for n in wrong]

    return problems


def day_ends(coefficients):
    """The positions where each day's series begins and ends, t = -1 and t = +1: days x axis."""
    signs = (-1.0) ** np.arange(coefficients.shape[-1])
    return (coefficients * signs).sum(axis=-1), coefficients.sum(axis=-1)


def check_joins(checks, files, bodies):
    """
    Every day's series begins where the day before ends, and every star's years are smooth. A span too short to have
    a join, one day or fewer than five years, has nothing to check. The record counts must be right (check_decisions).
    """
    problems = []
    header, records = files["solar_ephemeris"]
    most = 2 * checks.series_accuracy

    for body in bodies:
        coefficients = np.array([r.coefficient for r in records if r.body_index == body.number])

        if len(coefficients) < 2:
            print(f"Joins     {body.name:8} one day, no join to check")
            continue

        begins, ends = day_ends(coefficients)
        gap = np.linalg.norm(begins[1:] - ends[:-1], axis=1) / np.linalg.norm(ends[:-1], axis=1)
        worst = int(np.argmax(gap))

        print(f"Joins     {body.name:8} days meet within {gap[worst]:.1e} of its distance (day {worst + 1})")

        if gap[worst] > most:
            problems.append(f"{body.name}: day {worst + 1} begins {gap[worst]:.1e} of its distance from where day "
                            f"{worst} ends, more than {most:.0e}")

    header, records = files["star_positions"]

    if header.num_years < len(FOURTH_DIFFERENCE):
        print(f"Joins     stars    {header.num_years} years, fewer than {len(FOURTH_DIFFERENCE)}: nothing to check")
        return problems

    directions = np.array([(r.x, r.y, r.z) for r in records]).reshape(header.num_stars, header.num_years, 3)
    width = len(FOURTH_DIFFERENCE)
    fourth = sum(w * directions[:, n:header.num_years - width + 1 + n] for n, w in enumerate(FOURTH_DIFFERENCE))
    roughness = np.linalg.norm(fourth, axis=2) * ARCSECONDS
    star, first = np.unravel_index(np.argmax(roughness), roughness.shape)

    print(f"Joins     stars    fourth difference at most {roughness[star, first]:.3f}\" "
          f"(star {star}, years {first} to {first + width - 1})")

    if roughness[star, first] > checks.star_smoothness:
        problems.append(f"Star {star}: years {first} to {first + width - 1} are not smooth, fourth difference "
                        f"{roughness[star, first]:.3f}\", more than {checks.star_smoothness}\"")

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


def check_header_copies(layouts, files, folders):
    """Every header copy holds the header of the first copy, byte for byte, and nothing more."""
    from cardfiles import values

    problems = []

    for folder in folders:
        problems_before = len(problems)

        for name, layout in layouts.items():
            path = os.path.join(folder, layout.file)
            expected = layout.pack_header(**values(files[name][0], ("file_type",)))

            if not os.path.isfile(path):
                problems.append(f"{path} is missing")
                continue

            with open(path, "rb") as f:
                if f.read() != expected:
                    problems.append(f"{path} is not the header of the first copy")

        print(f"Headers   {folder}: {'as the first copy' if len(problems) == problems_before else 'DIFFERENT'}")

    return problems


def collection_layouts(definitions, data_set=None):
    """
    The layouts of each collection's four files, under its name, its index's (name_index) and its location index's and
    lists' (name_location_index, name_location_lists), with the collection's file names. Of those the data set carries, or of all of them
    without one.
    """
    from dataclasses import replace

    from generated.formats import LAYOUTS

    layouts = {}

    for c in definitions.collections:
        if data_set is None or data_set.name in c.sets:
            layouts[c.name] = replace(LAYOUTS["background_waypoints"], name=c.name, file=c.file)
            # A collection without a name index is seen near alone (decisions/collections.toml)
            if c.index:
                layouts[c.name + "_index"] = replace(LAYOUTS["background_index"], name=c.name + "_index",
                                                     file=c.index)

            layouts[c.name + "_location_index"] = replace(LAYOUTS["background_location_index"],
                                                          name=c.name + "_location_index", file=c.location_index)
            layouts[c.name + "_location_lists"] = replace(LAYOUTS["background_location_lists"],
                                                          name=c.name + "_location_lists", file=c.location_lists)

    return layouts


def sources_folder(folder):
    """Where the snapshots a set was made from are kept, beside its copies."""
    return os.path.join(folder, "sources")


def licences_folder(folder):
    """Where the licences of the set's collections go, beside its copies: their CSV, attribution and licence texts."""
    return os.path.join(folder, "licenses")


def kept_snapshot(folder, source):
    """The snapshot of source kept beside the set in folder; None if there is none."""
    import re

    pattern = re.compile("^" + re.escape(source.file).replace(re.escape("{date}"), r"\d{4}-\d{2}-\d{2}") + "$")
    here = sources_folder(folder)
    names = sorted(n for n in os.listdir(here) if pattern.match(n)) if os.path.isdir(here) else []
    return os.path.join(here, names[-1]) if names else None


def check_collections(definitions, data_set, files, folder):
    import collection_index
    import collections_osm
    from navification.location_hash import location_hash

    problems = []
    # Each collection's places, for those after it, as the build makes them (navimeris.make)
    built = {}

    for collection in definitions.collections:
        if data_set.name not in collection.sets:
            continue

        header, records = files[collection.name]
        index_header, vertices = files[collection.name + "_index"] if collection.index else (None, [])
        snapshot = kept_snapshot(folder, definitions.sources[collection.source])
        problems_before = len(problems)

        if snapshot is None:
            problems.append(f"{collection.file}: no snapshot kept beside the set in {sources_folder(folder)}")
            continue

        lights = kept_snapshot(folder, definitions.sources[collection.light_source]) if collection.light_source \
            else None

        if collection.light_source and lights is None:
            problems.append(f"{collection.file}: no Wikidata snapshot kept beside the set in {sources_folder(folder)}")
            continue

        _, expected, places = collections_osm.waypoints(collection, snapshot, lights, built)
        built[collection.name] = places
        names = [p["keys"] for p in places]

        if (header.num_slots, header.num_deleted, header.next_number) != (len(records), 0, len(records) + 1):
            problems.append(f"{collection.file}: the header counts {header.num_slots} slots, {header.num_deleted} "
                            f"deleted, next number {header.next_number}, for {len(records)} waypoints")

        keys = set()

        for slot, record in enumerate(records):
            location = collections_osm.location_of(record.latitude, record.longitude)
            what = f"{collection.file} slot {slot} ({record.name})"
            key = names[slot][0] if slot < len(names) and names[slot] else ""
            # A place without a name of its own is found by its number alone where the collection says so
            unnamed = slot < len(places) and not places[slot].get("named", True)

            if (record.slot, record.number, record.deleted) != (slot, slot + 1, 0):
                problems.append(f"{what}: slot {record.slot}, number {record.number}, deleted {record.deleted}")

            if record.provenance != collections_osm.PROVENANCE_COLLECTION or (not key and not unnamed) or                     (key and key in keys):
                problems.append(f"{what}: provenance {record.provenance}, or no name, or one the index already has")

            if not collection.contains(record.latitude, record.longitude):
                problems.append(f"{what}: outside the area")

            if max(abs(a - b) for a, b in zip(location, record.location)) > 1e-15:
                problems.append(f"{what}: its location is not its latitude and longitude's")

            if record.location_hash != location_hash(*record.location):
                problems.append(f"{what}: location hash {record.location_hash}, the model's "
                                f"{location_hash(*record.location)}")

            keys.add(key)

        if records != expected:
            problems.append(f"{collection.file}: not what the snapshot {os.path.basename(snapshot)} gives")

        if collection.index:
            problems += check_name_index(collection, records, names, (index_header, vertices))

        located = (files[collection.name + "_location_index"], files[collection.name + "_location_lists"])
        problems += check_location_index(collection, records, located)
        (_, near_vertices), (_, near_entries) = located

        csv_path = os.path.join(licences_folder(folder), f"{collection.name}.csv")

        if not os.path.exists(csv_path):
            problems.append(f"{collection.name}.csv: not beside the set in {licences_folder(folder)}")
        else:
            with open(csv_path, encoding="utf-8", newline="") as f:
                if f.read() != collections_osm.csv_text(records, places):
                    problems.append(f"{collection.name}.csv: not the waypoints of {collection.file}")

        described = sum(1 for r in records if r.description)
        borrowed = sum(1 for p in places if p["light_from"] == "wikidata")
        at_light = sum(1 for p in places if p["light_from"] == "entrance")
        unnamed = sum(1 for p in places if not p.get("named", True))
        print(f"Collected {collection.file:18} {len(records):6} waypoints, {described} described, "
              f"{borrowed} lights from Wikidata, {at_light} at their entrance light, {unnamed} without a name, from "
              f"{os.path.basename(snapshot)}"
              f"{' and ' + os.path.basename(lights) if lights else ''}; "
              f"{f'{collection.index} {len(vertices)} vertices, {index_header.match_count} names' if collection.index else 'no name index'}; "
              f"{collection.location_index} {len(near_vertices)} cells, "
              f"{collection.location_lists} {len(near_entries)} entries: {'as decided' if len(problems) == problems_before else 'WRONG'}")

    return problems


def check_name_index(collection, records, names, indexed):
    """The name index as the waypoints give it, every place found at its slot by each of its keys, and none by its
    number, which is not indexed (the user, 2026-12-24)"""
    import collection_index

    problems = []
    tree = collection_index.tree_of(records, names)

    if indexed != collection_index.index(records, names):
        problems.append(f"{collection.index}: not the index the waypoints give")

    lost = [r.name for r, keys in zip(records, names) if any(tree.lookup(k) != r.slot for k in keys)]
    numbered = [r.name for r in records if tree.lookup(f"WP{r.number}") is not None]

    if lost:
        problems.append(f"{collection.index}: {len(lost)} waypoints not found at their slot, {lost[:3]}")

    if numbered:
        problems.append(f"{collection.index}: {len(numbered)} waypoints found by their number, {numbered[:3]}")

    return problems


def check_location_index(collection, records, located):
    """
    The location index and its lists as the waypoints give them, and as the device reads them: every run ended by its
    flag where the vertex's length says, and every place found from its own hash. That a place near a cell is in its
    list is the model's, tested in NaviFication (quadrant_cells)
    """
    import location_index
    from navification.location_hash import location_hash

    problems = []
    (index_header, vertices), (lists_header, entries) = located

    if located != location_index.index(records, collection.listed_from):
        problems.append(f"{collection.location_index}: not the location index the waypoints give")

    depth = {0: 0}

    for vertex in vertices[1:]:
        depth[vertex.vertex] = depth[vertex.parent] + 1

        # Shorter than the collection is listed from: a cell on the way, without a list
        if depth[vertex.vertex] < collection.listed_from:
            if vertex.flags != 0:
                problems.append(f"{collection.location_index} vertex {vertex.vertex}: a list shorter than "
                                f"{collection.listed_from} characters")
                break
            continue

        length = vertex.flags >> 1
        run = []
        entry = vertex.value

        while entry < len(entries):
            run.append(entries[entry].value)

            if entries[entry].flags & location_index.LAST_OF_RUN:
                break

            entry += 1

        if not vertex.flags & 1 or length != min(len(run), location_index.RUN_MOST) or                 not all(0 <= slot < len(records) for slot in run):
            problems.append(f"{collection.location_index} vertex {vertex.vertex}: its run is not {length} places")
            break

    lost = [r.name for r in records if r.slot not in location_index.walk(vertices, entries, location_hash(*r.location))]

    if lost:
        problems.append(f"{collection.location_index}: {len(lost)} waypoints not found from their own hash, {lost[:3]}")

    # From the sea's points farthest from its places, one still listed at the widest zoom it is listed at
    from collections_osm import location_of

    for latitude, longitude in collection.far_points:
        listed = location_index.walk(vertices, entries, location_hash(*location_of(latitude, longitude)),
                                     collection.listed_from)
        if not listed:
            problems.append(f"{collection.location_index}: from {latitude}, {longitude} nothing listed at "
                            f"{collection.listed_from} characters")

    return problems


def check(definitions, data_set, folder, kernel, moons_kernel):
    """
    Checks the card files of the data set in folder: the first copy fully, the others against it. True if all is
    well; every problem is printed.
    """
    import magnetic
    from cardfiles import copy_folders, header_folders
    from generated.formats import DATA_LAYOUTS, FormatError

    folders = copy_folders(folder, data_set.copies)
    layouts = {**DATA_LAYOUTS, **collection_layouts(definitions, data_set)}

    try:
        files, problems = check_layout(layouts, folders[0])
        problems += check_copies(layouts, folders)
        problems += check_header_copies(layouts, files, header_folders(folder, data_set.header_copies))
    except (FormatError, OSError) as error:
        print(f"FAILED: {error}")
        return False

    decided = check_decisions(definitions, data_set, files)
    problems += decided

    # The series and the joins are read by the counts of the header: with records missing they cannot be checked
    if not decided:
        problems += check_accuracy(definitions, files, kernel)
        problems += check_joins(definitions.checks, files, definitions.bodies)
        problems += check_eclipses(definitions.eclipses, files, kernel, moons_kernel)
        problems += magnetic.check(definitions.magnetic, definitions, *files["magnetic_model"])

    problems += check_collections(definitions, data_set, files, folder)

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

    with SPK.open(source_path(definitions.kernel, definitions)) as kernel, \
            SPK.open(source_path(definitions.eclipses.kernel, definitions)) as moons_kernel:
        return 0 if check(definitions, data_set, folder, kernel, moons_kernel) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
