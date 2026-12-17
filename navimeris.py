"""
NaviMeris makes the card files of NaviPuter, the celestial navigation computer, from the NaviFication definitions:
the solar system's catalogue and ephemeris, the stars' catalogue and positions, and the calendar of the eclipses of
Jupiter's moons; and the collections the set carries, waypoint files made from snapshots of OpenStreetMap, such as the
lights of the world, with the index of their names (collections_osm.py, collection_index.py). It decides nothing itself. The bodies, the stars, the kernels and the spans are all in the definitions, the git submodule in NaviFication/.

    python navimeris.py SET [FOLDER]

SET is a data set of decisions/generation.toml, such as flash: one run makes all five files of that set, and the
collections it carries, in as many copies as the set has, each in a numbered folder: FOLDER/1, FOLDER/2 ..., and the headers alone in as many header
copies as it has: FOLDER/headers/1 ... FOLDER defaults to output/SET in the project.
The source files, the JPL kernels and Hipparcos, come from the NaviFication source cache, downloaded the first time.
A collection's snapshot of OpenStreetMap is taken afresh, or the latest in the cache when QLever cannot be reached, and
kept beside the set in FOLDER/sources: the set is checked against it. So is its snapshot of Wikidata, the lights of
the map's lighthouses that show none on the map, taken after it.
Every run starts by cleaning away the card files of an earlier one in FOLDER (cardfiles.clean). The files are checked
when made (verify.py); if any check fails, or the run stops on an error, the files are cleaned away too, so that only
a set that checks out is ever left in FOLDER.
"""

import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "NaviFication"))

import generate_formats  # noqa: E402
from navification.fetch import snapshot_path, source_path  # noqa: E402
from navification.load import DefinitionError, load  # noqa: E402

# The source of the stars: the hip numbers of stars.toml are Hipparcos numbers
STAR_SOURCE = "hipparcos"


def copies(count):
    return f"{count} {'copy' if count == 1 else 'copies'}"


def clear_snapshots(folder):
    """The snapshots of an earlier run beside the set removed."""
    os.makedirs(folder, exist_ok=True)

    for name in os.listdir(folder):
        if name.endswith(".json"):
            os.remove(os.path.join(folder, name))


def keep_snapshot(path, folder):
    """A copy of the snapshot beside the set; the copy's path."""
    import shutil

    target = os.path.join(folder, os.path.basename(path))
    shutil.copyfile(path, target)
    print(f"Snapshot  {os.path.basename(path)} kept beside the set")
    return target


def make(definitions, data_set, folders, header_folders, kernel, moons_kernel, sources_folder):
    """
    Writes the five card files of the data set into each of its copy folders, one file after the other, and the
    header of each into each header folder.
    """
    import cardfiles
    import eclipses
    import planets
    import stars

    first_day, days = planets.span(data_set)
    files = [
        (planets.CATALOGUE, lambda: planets.catalogue(definitions.bodies)),
        (planets.EPHEMERIS, lambda: planets.ephemeris(definitions.bodies, kernel, first_day, days)),
        (stars.CATALOGUE, lambda: stars.catalogue(definitions.stars)),
        (stars.POSITIONS, lambda: stars.positions(definitions.stars, source_path(STAR_SOURCE, definitions),
                                                  data_set.stars_start_year, data_set.stars_years)),
        (eclipses.CALENDAR, lambda: eclipses.calendar(definitions.eclipses, kernel, moons_kernel, data_set)),
    ]

    import collection_index
    import collections_osm
    import verify

    layouts = verify.collection_layouts(definitions, data_set)

    for collection in definitions.collections:
        if collection.name not in layouts:
            continue

        # A fresh snapshot, or the latest in the cache; kept beside the set, which is checked against it. Then the
        # Wikidata items of its lighthouses, for the lights the map does not show
        clear_snapshots(sources_folder)
        snapshot = keep_snapshot(snapshot_path(collection.source, definitions), sources_folder)
        lights = keep_snapshot(snapshot_path(collection.light_source, definitions, map_snapshot=snapshot),
                               sources_folder) if collection.light_source else None
        made = collections_osm.waypoints(collection, snapshot, lights)
        files.append((layouts[collection.name], lambda m=made: m[:2]))
        files.append((layouts[collection.name + "_index"], lambda m=made: collection_index.index(m[1], [p["keys"] for p in m[2]])))

    for layout, contents in files:
        started = time.monotonic()
        header, records = contents()
        paths, count = cardfiles.write(folders, layout, header, records)
        cardfiles.write_header(header_folders, layout, header)
        print(f"Made      {layout.file:18} {count:6} records, {os.path.getsize(paths[0]):8} bytes, "
              f"{copies(len(paths))}, {time.monotonic() - started:5.1f} s")


def main(arguments):
    from jplephem.spk import SPK

    if len(arguments) not in (1, 2):
        print(__doc__)
        return 2

    if not generate_formats.main():
        return 1

    import verify

    try:
        definitions = load(os.path.join(HERE, "NaviFication"))
    except DefinitionError as error:
        print(error)
        return 1

    data_set = next((s for s in definitions.data_sets if s.name == arguments[0]), None)

    if data_set is None:
        print(f"No data set {arguments[0]!r}; generation.toml has {', '.join(s.name for s in definitions.data_sets)}")
        return 2

    import cardfiles

    folder = arguments[1] if len(arguments) > 1 else os.path.join(HERE, "output", data_set.name)
    folders = cardfiles.copy_folders(folder, data_set.copies)
    header_folders = cardfiles.header_folders(folder, data_set.header_copies)
    print(f"NaviFication {definitions.revision or '(no commit)'}: the {data_set.name} set into {folder}, "
          f"{copies(data_set.copies)}, {data_set.header_copies} of the headers alone")

    from generated.formats import DATA_LAYOUTS

    # Every collection's file cleaned away, carried by the set or not, so that none of an earlier run is left
    made_here = {**DATA_LAYOUTS, **verify.collection_layouts(definitions)}
    removed = cardfiles.clean(folder, made_here)
    print(f"Clean     {removed} files of an earlier run removed")

    for copy_folder in folders + header_folders:
        os.makedirs(copy_folder, exist_ok=True)

    verified = False

    try:
        with SPK.open(source_path(definitions.kernel, definitions)) as kernel, \
                SPK.open(source_path(definitions.eclipses.kernel, definitions)) as moons_kernel:
            make(definitions, data_set, folders, header_folders, kernel, moons_kernel, verify.sources_folder(folder))
            verified = verify.check(definitions, data_set, folder, kernel, moons_kernel)
    finally:
        if not verified:
            removed = cardfiles.clean(folder, made_here)
            print(f"Clean     the set does not check out: its {removed} files removed")

    return 0 if verified else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
