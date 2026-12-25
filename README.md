# NaviMeris

The data pipeline of [NaviPuter](https://github.com/kvtorp/NaviPuter), a celestial navigation computer. It makes the
six card files the device reads: the solar system's catalogue and ephemeris (Chebyshev series fitted to JPL's DE440,
one per body and day), the navigation stars' catalogue and yearly positions (from Hipparcos), a calendar of the eclipses of Jupiter's moons
(from JPL's JUP365), a clock in the sky, and the magnetic model for the variation (NOAA's World Magnetic Model).

NaviMeris decides nothing itself. The bodies, the stars, the kernel, the spans and the file layouts are all in
[NaviFication](https://github.com/kvtorp/NaviFication), the definitions NaviPuter builds from too, included here as a
git submodule. The writers and readers of the files are generated from those definitions, so the pipeline cannot
write a layout the device does not read.

## Running it

    git clone --recurse-submodules https://github.com/kvtorp/NaviMeris.git
    pip install -r requirements.txt
    python navimeris.py flash

One run makes all five files of one data set (`decisions/generation.toml` in NaviFication), into `output/<set>` in the
project, or the folder given after the set's name. A set is made in as many copies as it decides, each in a numbered
folder: `output/sd/1`, `output/sd/2` ... NaviPuter keeps the copies on the card, and repairs one from another. A set
may also have header copies, each card file's header alone, in `output/<set>/headers/1` ...: the flash set has one,
for a damaged header with the card gone, as the header holds the span the records count from. The
source files are downloaded once into the NaviFication source cache, and used only when their size and SHA-256 are the
ones recorded.

Every run starts by removing the card files an earlier run left in the folder, and checks what it made. If a check
fails, or the run stops on an error, the files it made are removed too, so only a set that checks out is ever left
for the card or the flash upload. The checks: every file read back through the generated readers and
packed again byte for byte, every record at its index with its key fields within their bounds, the record counts
against the headers, the contents against the decisions, the series against the kernel at 17 points across every day, and the joins: each day's series begins
where the day before ends, and each star's years are smooth. Each eclipse is found to be the moment it
says. `python verify.py <set> [folder]` runs the checks alone.
`python -m unittest discover tests` plants records in the wrong place, in memory, and sees the checks find them, and holds the eclipses against the ones the
IMCCE (Observatoire de Paris) publishes, from its own theory of the moons.

Alpha Centauri A follows its orbit around the A-B barycentre, by the model in NaviFication's
`navification/models/alpha_centauri.py`, the one NaviPuter's test references use too.

## Files

| File | What |
|---|---|
| `navimeris.py` | makes one data set: the six files and the collections it carries, then the checks; with `--only`, one file of a set made again, as a newer magnetic model |
| `planets.py` | the solar system catalogue, and the ephemeris fitted to the kernel |
| `stars.py` | the star catalogue, and the star positions seen from the solar system barycentre |
| `eclipses.py` | the calendar of the eclipses of Jupiter's moons |
| `magnetic.py` | the magnetic model, checked against NOAA's test values |
| `collections_osm.py` | a collection: a waypoint file made from a snapshot of OpenStreetMap, such as the lights of the world |
| `collection_index.py` | a collection's name index, in the device's autocomplete index layout |
| `cardfiles.py` | writes a card file: header, then records, each in its place |
| `verify.py` | the checks |
| `tests/` | the checks tried on faults planted in a set as made |
| `generate_formats.py` | generates `generated/formats.py`, the writers and readers, from the definitions |
| `LICENSE` | the MIT licence, NaviMeris's own |
| `licenses/README.md` | the packages and data NaviMeris uses, their licences, and acknowledgements |

## Collections

Besides the six files, a data set may carry collections (NaviFication's `decisions/collections.toml`): background
information for the navigator, on the card only. A collection is two files: its places, in the layout of the device's
waypoints, and the index of their names, in the layout of the device's autocomplete index, made here as it is large.
The first is `lights.bin` with `lights.idx`, the lighthouses and major lights of the world that show a light, each
with its character in the compact form of the charts (`Fl(3)W.15s49m19M E2061.5`) and its location hash. Its snapshot
of OpenStreetMap is taken afresh at every run, from QLever (University of Freiburg), or the latest in NaviFication's
cache when QLever cannot be reached, and kept beside the set in `sources/`: the set is checked against it. A
lighthouse the map shows no light for takes the light of its Wikidata item, where it has one (Cap Spartel); those
items are a second snapshot, taken from Wikidata after the map's and kept beside it too. Wikidata is CC0.

The map data is © OpenStreetMap contributors, under the Open Database License (ODbL 1.0); a collection made from it is
a derived database, offered under the same licence. So every run writes the collection as CSV into `licenses/` beside the set, as
`lights.csv`, with a `README.txt` of the attribution and sources and the ODbL's text, to go on the card with it: the
derived database in a form any program reads, as the licence asks. The check of the set compares the CSV with
`lights.bin`.

## Licence

MIT, in `LICENSE`; the collections' data under the ODbL, as above.

Written with Claude, Anthropic's AI model. The author set the direction, the decisions and the principles, and
reviewed the work; much of the code was written by Claude.
