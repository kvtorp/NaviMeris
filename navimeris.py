"""
NaviMeris makes the card files of NaviPuter, the celestial navigation computer, from the NaviFication definitions:
the solar system's catalogue and ephemeris, the stars' catalogue and positions, the calendar of the eclipses of
Jupiter's moons, and the magnetic model; and the collections the set carries, waypoint files made from snapshots of OpenStreetMap, such as the
lights of the world, with the index of their names (collections_osm.py, collection_index.py). It decides nothing itself. The bodies, the stars, the kernels and the spans are all in the definitions, the git submodule in NaviFication/.

    python navimeris.py SET [FOLDER]
    python navimeris.py SET FOLDER --only FILE

SET is a data set of decisions/generation.toml, such as flash: one run makes all six files of that set, and the
collections it carries, in as many copies as the set has, each in a numbered folder: FOLDER/1, FOLDER/2 ..., and the headers alone in as many header
copies as it has: FOLDER/headers/1 ... FOLDER defaults to output/SET in the project.
The source files, the JPL kernels and Hipparcos, come from the NaviFication source cache, downloaded the first time.
A collection's snapshot of OpenStreetMap is taken afresh, or the latest in the cache when QLever cannot be reached, and
kept beside the set in FOLDER/sources: the set is checked against it. So is its snapshot of Wikidata, the lights of
the map's lighthouses that show none on the map, taken after it. The collections go into FOLDER/licenses too, as CSV,
with the attribution and the ODbL's text, as the licence asks of a derived database given out.
With --only, one card file of the set, such as magnetic.bin, is made again in an existing set in FOLDER, in all its
copies and header copies, and checked with the rest of the set as it is: the way a newer magnetic model reaches a card
already in use. Only that file is cleaned away first, or after a failed check.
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


LICENCE_README = """The collections on this card, made by NaviMeris (https://github.com/kvtorp/NaviMeris) from snapshots
of the map and of Wikidata.

{sections}
Each CSV is the same database as its .bin, in CSV, UTF-8, one place a line: its waypoint number, name, description
(for a light its characteristic, the charts' compact form), Admiralty number, latitude and longitude (WGS 84,
degrees), location hash, where its position or light came from (map, wikidata, entrance, middle), its OpenStreetMap
element and Wikidata item, and the names it is found by.

Map data (c) OpenStreetMap contributors, https://www.openstreetmap.org/copyright. The map's data is available under
the Open Database License (ODbL 1.0), in odbl-1.0.txt here and at https://opendatacommons.org/licenses/odbl/1-0/.
Every collection's .bin, its indexes and its CSV are derived databases of it, and are offered under the same licence.

What is taken from Wikidata (https://www.wikidata.org) is under CC0 1.0,
https://creativecommons.org/publicdomain/zero/1.0/.
"""

# One collection's part of the README
LICENCE_SECTION = """{file}{index}{csv}: {count} places, {title}{borrowed}, from:

    {snapshots}
"""


def clean_licences(folder, definitions):
    """
    The files a run writes into the licences folder removed: the CSV of each collection, the README, the ODbL's text;
    then the folder, if left empty. Nothing else there is touched. Returns how many were removed.
    """
    removed = 0

    for name in ["README.txt", "odbl-1.0.txt"] + [f"{c.name}.csv" for c in definitions.collections]:
        path = os.path.join(folder, name)

        if os.path.exists(path):
            os.remove(path)
            removed += 1

    if os.path.isdir(folder) and not os.listdir(folder):
        os.rmdir(folder)

    return removed


def write_licences(folder, collection, records, places, snapshots, sections):
    """
    The collection as CSV beside the set, with the attribution and the ODbL's text: what the licence asks of a
    derived database given out, on the card with it (the user, 2026-12-18). The README tells of every collection made
    so far, its part added to sections.
    """
    import shutil
    import collections_osm

    os.makedirs(folder, exist_ok=True)
    csv_name = f"{collection.name}.csv"

    with open(os.path.join(folder, csv_name), "w", encoding="utf-8", newline="") as out:
        out.write(collections_osm.csv_text(records, places))

    borrowed = sum(1 for p in places if p["light_from"] == "wikidata")
    index = f", {collection.index} and " if collection.index else " and "
    sections.append(LICENCE_SECTION.format(file=collection.file, index=index, csv=csv_name,
                                           count=len(records), title=collection.title,
                                           borrowed=f", the lights of {borrowed} of them Wikidata's" if borrowed else "",
                                           snapshots="\n    ".join(os.path.basename(s) for s in snapshots if s)))
    readme = LICENCE_README.format(sections="\n".join(sections))

    with open(os.path.join(folder, "README.txt"), "w", encoding="utf-8", newline="\n") as out:
        out.write(readme)

    shutil.copyfile(os.path.join(HERE, "licenses", "odbl-1.0.txt"), os.path.join(folder, "odbl-1.0.txt"))
    print(f"Licences  {csv_name}, README.txt and odbl-1.0.txt in {folder}")


def make(definitions, data_set, folders, header_folders, kernel, moons_kernel, sources_folder, only=None):
    """
    Writes the six card files of the data set into each of its copy folders, one file after the other, and the
    header of each into each header folder.
    """
    import cardfiles
    import eclipses
    import magnetic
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
        (magnetic.MODEL, lambda: magnetic.model_file(definitions.magnetic, definitions)),
    ]

    import collection_index
    import collections_osm
    import location_index
    import verify

    if only:
        files = [(layout, contents) for layout, contents in files if layout.file == only]
        made_files(files, folders, header_folders)
        return

    layouts = verify.collection_layouts(definitions, data_set)
    # Each collection's places, for those after it: the lights left to the lights, the harbours' entrance lights
    built = {}
    sections = []
    clear_snapshots(sources_folder)

    for collection in definitions.collections:
        if collection.name not in layouts:
            continue

        # A fresh snapshot, or the latest in the cache; kept beside the set, which is checked against it. Then the
        # Wikidata items of its lighthouses, for the lights the map does not show
        snapshot = keep_snapshot(snapshot_path(collection.source, definitions), sources_folder)
        lights = keep_snapshot(snapshot_path(collection.light_source, definitions, map_snapshot=snapshot),
                               sources_folder) if collection.light_source else None
        made = collections_osm.waypoints(collection, snapshot, lights, built)
        built[collection.name] = made[2]
        write_licences(verify.licences_folder(os.path.dirname(sources_folder)), collection, made[1], made[2],
                       [snapshot, lights], sections)
        files.append((layouts[collection.name], lambda m=made: m[:2]))
        if collection.index:
            files.append((layouts[collection.name + "_index"],
                          lambda m=made: collection_index.index(m[1], [p["keys"] for p in m[2]])))

        located = location_index.index(made[1], collection.listed_from)
        files.append((layouts[collection.name + "_location_index"], lambda l=located: l[0]))
        files.append((layouts[collection.name + "_location_lists"], lambda l=located: l[1]))

    made_files(files, folders, header_folders)


def made_files(files, folders, header_folders):
    import cardfiles

    for layout, contents in files:
        started = time.monotonic()
        header, records = contents()
        paths, count = cardfiles.write(folders, layout, header, records)
        cardfiles.write_header(header_folders, layout, header)
        print(f"Made      {layout.file:18} {count:6} records, {os.path.getsize(paths[0]):8} bytes, "
              f"{copies(len(paths))}, {time.monotonic() - started:5.1f} s")


def main(arguments):
    from jplephem.spk import SPK

    only = None

    if len(arguments) == 4 and arguments[2] == "--only":
        only = arguments[3]
        arguments = arguments[:2]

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

    # Every collection's file cleaned away, carried by the set or not, so that none of an earlier run is left; with
    # --only, that file alone
    made_here = {**DATA_LAYOUTS, **verify.collection_layouts(definitions)}

    if only:
        made_here = {name: layout for name, layout in DATA_LAYOUTS.items() if layout.file == only}

        if not made_here:
            print(f"No card file {only!r} the pipeline makes on its own; it makes "
                  f"{', '.join(layout.file for layout in DATA_LAYOUTS.values())}")
            return 2

    licences = 0 if only else clean_licences(verify.licences_folder(folder), definitions)
    removed = cardfiles.clean(folder, made_here) + licences
    print(f"Clean     {removed} files of an earlier run removed")

    for copy_folder in folders + header_folders:
        os.makedirs(copy_folder, exist_ok=True)

    verified = False

    try:
        with SPK.open(source_path(definitions.kernel, definitions)) as kernel, \
                SPK.open(source_path(definitions.eclipses.kernel, definitions)) as moons_kernel:
            make(definitions, data_set, folders, header_folders, kernel, moons_kernel, verify.sources_folder(folder),
                 only)
            verified = verify.check(definitions, data_set, folder, kernel, moons_kernel)
    finally:
        if not verified:
            licences = 0 if only else clean_licences(verify.licences_folder(folder), definitions)
            removed = cardfiles.clean(folder, made_here) + licences
            print(f"Clean     the set does not check out: {removed} files removed")

    return 0 if verified else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
