"""
A collection (NaviFication decisions/collections.toml): the lights of the world, or of an area, made from a snapshot
of OpenStreetMap into a background waypoints file, in the waypoints layout, as the device reads the navigator's own;
the index of their names is made from it by collection_index.py.

The places are what shows a light (the user, 2026-12-17: "only stuff that actually has lights on"). A building
(man_made=lighthouse) and a light nearer than same_place metres are one place, and so are two elements that describe
the same light: what is left of a group is each distinct light in it, the building's name lent to a light that has
none. A building without a light is left out, named or not, and so is an extinguished light; a seamark light whose
character the map does not know is still a light, kept without a description.

A waypoint's description is the light's character in the compact form of the charts (IHO INT 1, the Admiralty List of
Lights): Fl(2)W.12s35m15M, a group flashing two, white, every 12 seconds, 35 metres above the sea, seen 15 nautical
miles. Sectors of one character run their colours together in the order W R G and their ranges likewise:
Fl(3)WRG.15s28m22/18/17M. Lights of different characters on one place are joined by " + ". An aero light is marked
Aero. Where the description is longer than the field, the height goes first, then the ranges, then the period; what
is left is cut. The Admiralty number of the light (seamark:light:reference) closes the description when it fits.

Names are made ASCII (unidecode), as the device shows them: the seamark name first, then the English name, then the
name. They are found by what is their own, whatever the language: the words for lighthouse (name_words), which the
collection says already, and the small words (filler_words) are taken out, and the words for a kind of place
(place_words) put after the rest: "Cabo de Formentor" is Formentor Cabo, "Far de Isla Tarifa" Tarifa Isla; a place left without a name is called by its Admiralty number, or by its
position in whole degrees, Light 54N132W, so that Find reaches it there. A place with no name, no number and no
character is left out: nothing tells what or which it is, and it is often a building mapped from above. Names
are made unique as the device makes the navigator's, Vidio-2 after Vidio, against the names and the Admiralty numbers
both, so that the index finds each; a harbour at an entrance light, on the coast, keeps the name before one inland.
A place is found by its names and its Admiralty number, never by its number, which changes when the set is made
again (the user, 2026-12-24). The places are numbered in the order of their Admiralty numbers, which run along
the coasts, and those without one after them, west to east. Each has its location hash (navification.location_hash).
"""

import csv
import io
import json
import math
import re

from unidecode import unidecode

from generated.formats import (BACKGROUND_WAYPOINTS_DESCRIPTION_LENGTH as DESCRIPTION_LENGTH,
                               BACKGROUND_WAYPOINTS_PROVENANCE_COLLECTION as PROVENANCE_COLLECTION, LAYOUTS)
from navification.location_hash import location_hash

LAYOUT = LAYOUTS["background_waypoints"]
NAME_LENGTH = 16

# The names the device keeps for its places (waypoint_library.cpp): never a collection's
RESERVED_NAMES = ("ORIGIN", "DESTINATION", "FIX")
EARTH_RADIUS = 6371008.8                # metres, the mean radius: for "same place" only
WGS84_FLATTENING = 1 / 298.257223563

COLOURS = {"white": "W", "red": "R", "green": "G", "yellow": "Y", "blue": "Bu", "orange": "Or", "violet": "Vi",
           "amber": "Am"}
COLOUR_ORDER = ["W", "R", "G", "Y", "Bu", "Or", "Vi", "Am"]

# OpenSeaMap's characters to the abbreviations of the charts
CHARACTERS = {"FlLFl": "Fl+LFl", "OcFl": "Oc+Fl", "FLFl": "F+LFl", "FFl": "FFl", "Al.Oc": "Al.Oc", "Al.Fl": "Al.Fl",
              "Al.LFl": "Al.LFl", "Al.FFl": "Al.FFl", "Al.Gr": "Al.Gr", "Q+LFl": "Q+LFl", "VQ+LFl": "VQ+LFl",
              "UQ+LFl": "UQ+LFl"}


# ************** Places on the Earth

def metres_between(a, b):
    """The distance between two places, metres, on a sphere: near enough to tell one place from two."""
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS * math.asin(min(1.0, math.sqrt(h)))


def location_of(latitude, longitude):
    """The earth-fixed geocentric unit vector of a geodetic position, as the device makes it (position_at_lat_lon)."""
    geodetic = math.radians(latitude)
    geocentric = math.atan2((1 - WGS84_FLATTENING) ** 2 * math.sin(geodetic), math.cos(geodetic))
    lon = math.radians(longitude)
    # A tuple, as the generated reader gives an array back
    return math.cos(geocentric) * math.cos(lon), math.cos(geocentric) * math.sin(lon), math.sin(geocentric)


# ************** The lights

def lights_of(tags):
    """Each light an element carries: seamark:light:* alone, or seamark:light:1:*, :2:* ..., as dicts of its fields."""
    lights = {}

    for key, value in tags.items():
        match = re.match(r"^seamark:light:(?:(\d+):)?([a-z_]+)$", key)

        if match and match.group(2) != "reference":
            lights.setdefault(int(match.group(1) or 0), {})[match.group(2)] = value

    # A sector the map gives no character, of the same period and group as one it does: a sector of that light.
    # Le Hourdel, Oc(3) WG 12s: the white sector, 12 M, is mapped without its Oc
    characters = {(light.get("period", ""), light.get("group", "")): light["character"]
                  for light in lights.values() if "character" in light}

    for light in lights.values():
        character = characters.get((light.get("period", ""), light.get("group", "")))

        if "character" not in light and character and (light.get("colour") or light.get("range")):
            light["character"] = character

    return [lights[k] for k in sorted(lights) if "character" in lights[k]]


def number_text(value):
    """A number as charts write it: 12, 7.5; None for what is not a number."""
    try:
        number = float(str(value).split(";")[0].replace(",", "."))
    except ValueError:
        return None

    return f"{number:g}"


def character_text(light):
    """Fl(2), Mo(U), Al.Fl: the character and its group."""
    character = light.get("character", "").strip()
    character = CHARACTERS.get(character, character)
    group = light.get("group", "").strip().strip("()")
    return f"{character}({group})" if group else character


def colours_text(colours):
    codes = {COLOURS[c] for c in colours if c in COLOURS}
    return "".join(c for c in COLOUR_ORDER if c in codes)


def describe_within(lights, length):
    """The description of a place's lights in at most length characters, without its Admiralty number."""
    return describe(lights, "", length)


def describe(lights, reference, length=DESCRIPTION_LENGTH):
    """
    The description of a place's lights, at most the field's length (or length), as the module's docstring tells; ""
    for none.
    """
    patterns = {}

    for light in lights:
        key = (character_text(light), number_text(light.get("period", "")), light.get("category", ""))
        pattern = patterns.setdefault(key, {"colours": [], "ranges": [], "heights": []})
        pattern["colours"] += light.get("colour", "").split(";")
        pattern["ranges"] += [r for r in [number_text(light.get("range", ""))] if r]
        pattern["heights"] += [h for h in [number_text(light.get("height", ""))] if h]

    def text(height, ranges, period):
        parts = []

        for (character, period_text, category), pattern in patterns.items():
            distinct = sorted(set(pattern["ranges"]), key=float, reverse=True)
            rest = (f"{period_text}s" if period and period_text else "") + \
                   (f"{max(pattern['heights'], key=float)}m" if height and pattern["heights"] else "") + \
                   ("/".join(distinct) + "M" if ranges and distinct else "")
            light = character + colours_text(pattern["colours"]) + ("." + rest if rest else "")
            parts.append(("Aero " if "aero" in category else "") + light)

        return " + ".join(parts)

    if not patterns:
        return ""

    candidates = [text(True, True, True), text(False, True, True), text(False, False, True), text(False, False, False)]
    best = next((c for c in candidates if len(c) <= length), candidates[-1][:length])
    closing = f" {reference}" if reference else ""
    return best + closing if len(best + closing) <= length else best


# ************** The lights of Wikidata, where the map shows none

# A light characteristic as Wikidata writes it, the charts' way: Fl(4) W 20s, Iso WRG 8s, F R, Al.Fl WR 10s. What
# follows it may only be a remark in brackets, (current); anything else, and the text is not read
WIKIDATA_CHARACTER = re.compile(
    r"^\s*(?P<alternating>Al\.\s*)?(?P<character>IVQ|IQ|LFl|VQ|UQ|Iso|Oc|Fl|Q|F|Mo|Dir)"
    r"\s*(?:\((?P<group>[^)]*)\))?\s*(?P<colours>(?:W|R|G|Y|Bu)+)?\s*\.?\s*"
    r"(?:(?P<period>\d+(?:[.,]\d+)?)\s*s(?:ec)?\b)?\s*(?:\([^)]*\))?\s*$")

# Words that say a light no longer shines, or never was a light for the sea
WIKIDATA_DARK = re.compile(r"(?i)exting|not in use|decorative|unlit|disused|inactive|discontinued|\bwas\b|zuletzt|"
                           r"former")

COLOUR_NAMES = {code: name for name, code in COLOURS.items()}


def wikidata_light(entry):
    """
    The lights of a Wikidata entry (navification.fetch, wikidata_lights) as the map's light tags would give them, for
    describe: one for each range, as a light with sectors has. [] for an item that has ended, or whose characteristic
    does not read as the charts write it, or says it is dark.
    """
    character = (entry.get("character") or [""])[0]
    match = WIKIDATA_CHARACTER.match(character)

    if entry.get("ended") or not match or WIKIDATA_DARK.search(character):
        return []

    colours = re.findall(r"Bu|W|R|G|Y", match.group("colours") or "")
    light = {"character": ("Al." if match.group("alternating") else "") + match.group("character"),
             "colour": ";".join(COLOUR_NAMES[c] for c in colours)}
    light.update({k: v for k, v in (("group", match.group("group")), ("period", match.group("period")),
                                    ("height", (entry.get("height") or [None])[0])) if v})
    return [dict(light, range=r) for r in entry.get("range", [])] or [light]


def read_lights(path):
    """The entries of a Wikidata snapshot by their items; {} for no snapshot."""
    if not path:
        return {}

    with open(path, encoding="utf-8") as f:
        return {entry["id"]: entry for entry in json.load(f)}


def borrowed_light(group, borrowed):
    """
    For a group that shows no light on the map: (the element, its lights, its Admiralty number) from the first of
    its elements whose Wikidata item has a light; None if none has.
    """
    for element in group:
        for item in element["tags"].get("wikidata", "").split(";"):
            entry = borrowed.get(item.strip(), {})
            lights = wikidata_light(entry)

            if lights:
                return element, lights, (entry.get("admiralty") or [""])[0]

    return None


def folded(word):
    """A word as the word lists are compared: ASCII, lower case, no apostrophe: Ra's is ras."""
    return unidecode(word).lower().replace("'", "").replace("’", "")


def words_of(name, collection=None):
    """
    The words of a name. A small word glued to the next by an apostrophe, as d'Alcanada or dell'Isola, counts as two;
    a word with an apostrophe of its own, as Ra's or Sant'Antioco, as one. Without a collection, any single letter so
    glued.
    """
    filler = {folded(w) for w in collection.filler_words} if collection else set()

    def glued(match):
        small = folded(match.group(1))
        apart = small in filler or len(small) == 1
        return match.group(1) + match.group(2) + (" " if apart else "")

    return re.sub(r"\b(\w+)(['’])(?=\w)", glued, name).split()


def index_words(name, collection):
    """
    The words of a name as the index takes them: an abbreviation's dot taken off, St. is St, and words joined by a
    hyphen apart, Ra's-e Nay Band is Ra's e Nay Band, so that what is typed need not guess the marks. A dot or hyphen
    between digits, as in an Admiralty number, is kept.
    """
    name = re.sub(r"(?<=[^\W\d])\.", " ", name)
    name = re.sub(r"(?<=[^\W\d])-|-(?=[^\W\d])", " ", name)
    return words_of(name, collection)


def without_lighthouse(name, collection):
    """
    The name as shown: without a word for lighthouse at the start, with the small word after it, and at the end, as
    the collection says it already ("Faro de Vidio" is Vidio). "" when nothing else is left.
    """
    tokens = words_of(name, collection)
    lighthouse = {folded(w) for w in collection.name_words} if collection else set()
    filler = {folded(w) for w in collection.filler_words} if collection else set()

    if len(tokens) > 1 and folded(tokens[0]) in lighthouse:
        tokens = tokens[1:]

        if len(tokens) > 1 and folded(tokens[0]) in filler:
            tokens = tokens[1:]

    if len(tokens) > 1 and folded(tokens[-1]) in lighthouse:
        tokens = tokens[:-1]

    text = " ".join(tokens).replace("' ", "'")
    return "" if folded(text) in lighthouse else text


def own_name(name, collection):
    """
    The name by what is its own, as the index holds it (the user, 2026-12-17: the name shown is what is on file, as
    in an encyclopedia; the indexing is what matters): the words for lighthouse and the small words taken out wherever
    they are, the words for a kind of place put after the rest, in their order. "Cabo de Formentor" is found as
    Formentor Cabo, "Far de Isla Tarifa" as Tarifa Isla. The name itself when nothing of its own is left.
    """
    tokens = index_words(name, collection)
    lighthouse = {folded(w) for w in collection.name_words} if collection else set()
    filler = {folded(w) for w in collection.filler_words} if collection else set()
    place = {folded(w) for w in collection.place_words} if collection else set()
    kept = [w for w in tokens if folded(w) not in lighthouse and folded(w) not in filler]
    own = [w for w in kept if folded(w) not in place]
    kinds = [w for w in kept if folded(w) in place]
    text = " ".join(own + kinds).replace("' ", "'")
    return text if index_key(text) else name


# The name tags without a collection to say them, for the tests
SHOWN_NAME = ("seamark:name", "name:en", "name", "int_name")


def clean(text, collection):
    """A name ASCII, its spaces single, without the words for lighthouse (without_lighthouse)."""
    name = unidecode(text).strip()
    name = re.sub(r"\s+", " ", re.sub(r"[^ -~]", "", name))
    return without_lighthouse(name, collection)


def ascii_name(tags, collection=None):
    """
    The place's name as shown, from the first of the collection's shown_name tags it has, ASCII, without the words for
    lighthouse, whole: cut to the field when written; "" for none.
    """
    for key in (collection.shown_name if collection else SHOWN_NAME):
        name = clean(tags.get(key, ""), collection)

        if name:
            return name

    return ""


def names_of(tags, collection):
    """Every name a place is found by, of the collection's index_names tags: its own and the English; ; parts apart."""
    names = []

    for key in (collection.index_names if collection else SHOWN_NAME):
        for part in tags.get(key, "").split(";"):
            name = clean(part, collection)

            if name and name not in names:
                names.append(name)

    return names


def reference_of(tags):
    """The Admiralty number, as E 2070 becomes E2070; "" for none."""
    reference = tags.get("seamark:light:reference", "") or tags.get("seamark:light:1:reference", "")
    return re.sub(r"\s+", "", unidecode(reference))[:12]


def reference_key(reference):
    """The order of Admiralty numbers: the volume letter, then the number, 2061.5 before 2070."""
    match = re.match(r"^([A-Z]+)(\d+(?:\.\d+)?)", reference)
    return (match.group(1), float(match.group(2))) if match else None


def unlit(tags):
    """An extinguished light, or one marked out of use: not shown."""
    return bool(re.search(r"extinguished|unlit|disused", tags.get("seamark:status", "") +
                          tags.get("seamark:light:status", "")))


# ************** The places

def has_tag(tags, tag):
    """Whether the tags have key=value, a value of several, a;b, counting as each of them."""
    key, value = tag.split("=", 1)
    return value in [v.strip() for v in tags.get(key, "").split(";")]


def taken(collection, element):
    """
    Whether an element is of the collection: of its seamark types, a lighthouse building where it takes structures,
    showing a light where it takes the lit, or of its tags; never of its left_out_types, nor gone, nor outside its area.
    """
    tags = element.get("tags", {})
    kind = tags.get("seamark:type", "") in collection.seamark_types
    structure = collection.structures and tags.get("man_made") == "lighthouse"
    lit = collection.lit and bool(lights_of(tags))
    tagged = any(has_tag(tags, t) for t in collection.tags)
    left_out = tags.get("seamark:type", "") in collection.left_out_types
    gone = any(tags.get(k) == "yes" for k in ("disused", "abandoned", "ruins", "demolished")) or unlit(tags)
    placed = element.get("lat") is not None and element.get("lon") is not None
    return ((kind or structure or lit or tagged) and not left_out and not gone and placed and
            collection.contains(element["lat"], element["lon"]))


def local_aid(collection, element, lights, group):
    """
    Whether a light is a local aid, not a lighthouse, as the collection reads it from the map (decisions/collections
    .toml, the user 2026-12-18): below landfall_range, of a local seamark type, all its lights of local categories or
    characters, none white, or named a range light by a name of it or of the building beside it. A light seen
    landfall_range or more is never one: it is seen from open water.
    """
    ranges = [float(r) for r in (number_text(light.get("range", "")) for light in lights) if r]

    if ranges and max(ranges) >= collection.landfall_range:
        return False

    def all_of(field, values):
        return bool(lights) and all(set(light.get(field, "").split(";")) & set(values) for light in lights)

    whites = [light for light in lights if "white" in light.get("colour", "").split(";")]
    coloured = [light for light in lights if light.get("colour", "")]
    local_words = {folded(w) for w in collection.local_name_words}
    named = {folded(w) for e in group for key, value in e["tags"].items() if "name" in key
             for w in re.split(r"[\s/,;()-]+", value) if w}

    return (element["tags"].get("seamark:type", "") in collection.local_seamark_types or
            all_of("category", collection.local_categories) or
            all_of("character", collection.local_characters) or
            (bool(coloured) and not whites) or
            bool(named & local_words))


def groups(elements, same_place):
    """The elements in groups of those nearer than same_place to one another, through any chain of them."""
    parent = list(range(len(elements)))

    def root(n):
        while parent[n] != n:
            parent[n] = parent[parent[n]]
            n = parent[n]
        return n

    cell = same_place / 111000          # degrees of latitude: the grid that finds the near ones
    grid = {}

    for n, element in enumerate(elements):
        key = (int(element["lat"] // cell), int(element["lon"] // cell))
        grid.setdefault(key, []).append(n)

    for n, element in enumerate(elements):
        i, j = int(element["lat"] // cell), int(element["lon"] // cell)

        for di in (-1, 0, 1):
            for dj in (-2, -1, 0, 1, 2):
                for m in grid.get((i + di, j + dj), []):
                    if m > n and metres_between((element["lat"], element["lon"]),
                                                (elements[m]["lat"], elements[m]["lon"])) < same_place:
                        parent[root(m)] = root(n)

    together = {}

    for n in range(len(elements)):
        together.setdefault(root(n), []).append(elements[n])

    return list(together.values())


# The cardinal marks' quarters, as the map tags them, and the letter a chart gives them
CARDINAL_LETTERS = {"north": "N", "east": "E", "south": "S", "west": "W"}


def cardinal_of(tags):
    """A cardinal mark's letter, N E S W, and buoy or beacon; ("", "") for no cardinal mark."""
    kind = tags.get("seamark:type", "")

    if kind not in ("buoy_cardinal", "beacon_cardinal"):
        return "", ""

    letter = CARDINAL_LETTERS.get(tags.get(f"seamark:{kind}:category", ""), "")
    return letter, "buoy" if kind == "buoy_cardinal" else "bcn"


def mark_description(tags, description, lights=(), reference=""):
    """
    A cardinal mark's description: its quarter and kind before its light, N card buoy VQ.W, its Admiralty number after
    where it fits, as a light's; else the light's description.
    """
    letter, kind = cardinal_of(tags)

    if not kind:
        return description

    mark = f"{letter + ' ' if letter else ''}card {kind}"
    light = describe(lights, "") if lights else ""
    room = DESCRIPTION_LENGTH - len(mark) - 1
    light = describe_within(lights, room) if light and len(light) > room else light
    text = f"{mark}{' ' + light if light else ''}"
    return text + f" {reference}" if reference and len(text) + 1 + len(reference) <= DESCRIPTION_LENGTH else text


def beside_index(places):
    """The places of the collection beside, by their elements and by their grid cell: to leave them to it."""
    cells = {}

    for place in places:
        cells.setdefault(grid_cell(place["latitude"], place["longitude"]), []).append(place)

    return {"osm": {p["osm"] for p in places}, "cells": cells}


def grid_cell(latitude, longitude):
    """A cell of a coarse grid, a hundredth of a degree: the near places found among the few in it and around it."""
    return int((latitude + 90) * 100), int((longitude + 180) * 100)


def near_places(index, latitude, longitude):
    """The places of a grid index in the cell of a position and the eight around it."""
    row, column = grid_cell(latitude, longitude)
    return [p for r in (row - 1, row, row + 1) for c in (column - 1, column, column + 1)
            for p in index["cells"].get((r, c), [])]


def beside_place(beside, element, description):
    """Whether an element is a place of the collection beside: the same element, or the same light within 150 m."""
    if beside is None:
        return False

    if f"{element['type']}/{element['id']}" in beside["osm"]:
        return True

    here = (element["lat"], element["lon"])
    return any(p["description"] == description and description and
               metres_between(here, (p["latitude"], p["longitude"])) < 150
               for p in near_places(beside, *here))


def places_of(collection, elements, borrowed=None, beside=None):
    """
    The places of the collection, as dicts: each distinct light of a group; a seamark light without a character where
    the group has no other; for a group of buildings without a light, the light of the Wikidata item of one of them,
    from borrowed (read_lights), where it has one, else nothing. A place of the collection beside (beside_index) is
    left to it.
    """
    places = []

    for group in groups([e for e in elements if taken(collection, e)], collection.same_place):
        group.sort(key=lambda e: (e["type"] != "node", e["id"]))
        names = [ascii_name(e["tags"], collection) for e in group if ascii_name(e["tags"], collection)]
        references = [reference_of(e["tags"]) for e in group if reference_of(e["tags"])]
        lit = [e for e in group if lights_of(e["tags"])]
        seamarks = [e for e in group if e["tags"].get("seamark:type", "") in collection.seamark_types]

        # What shows a light: the lights with their character, else a seamark light the map knows no character for
        shown = lit or seamarks[:1]

        # A lighthouse the map knows no light for, whose Wikidata item has one: Cap Spartel, Fl(4) W 20s
        from_wikidata = None if shown else borrowed_light(group, borrowed or {})
        shown = shown or ([from_wikidata[0]] if from_wikidata else [])

        if not shown:
            continue

        seen = set()
        # The group's Admiralty number, for a light without its own, where only one light can be meant
        lent = references[0] if references and len(shown) <= 1 else ""

        for element in shown:
            lights = from_wikidata[1] if from_wikidata else lights_of(element["tags"])
            reference = reference_of(element["tags"]) or (from_wikidata[2] if from_wikidata else "") or lent
            description = describe(lights, reference)

            # A local aid is the lights' to leave out, where a collection draws the line; a place of the collection
            # beside, the lighthouses, is not this one's
            aid = collection.landfall_range > 0 and local_aid(collection, element, lights, group)

            if description in seen or aid or beside_place(beside, element, description):
                continue

            name = ascii_name(element["tags"], collection) or (names[0] if names else "") or reference
            shown_description = mark_description(element["tags"], description, lights, reference)

            # Nothing to know it by but that it is a light: no name, no number, no character. Often a building mapped
            # from above, in doubt; it could be found by nothing, nor told from another
            if not (name or shown_description):
                continue

            seen.add(description)
            named = bool(name)
            letter, kind = cardinal_of(element["tags"])
            word = f"Card {letter}".strip() if kind else collection.unnamed
            name = name or position_name(element["lat"], element["lon"], word)

            # Found by its own names, and by the building's beside it: Cabo de Caballeria by cavalleria
            found_by = names_of(element["tags"], collection)
            found_by += [n for e in group if e not in shown for n in names_of(e["tags"], collection)
                         if n not in found_by]
            places.append({"name": name, "names": found_by, "description": shown_description, "reference": reference,
                           "named": named or collection.index_unnamed,
                           "latitude": element["lat"], "longitude": element["lon"],
                           "osm": f"{element['type']}/{element['id']}",
                           "wikidata": element["tags"].get("wikidata", ""),
                           "light_from": "wikidata" if from_wikidata else "map"})

    places.sort(key=lambda p: (reference_key(p["reference"]) is None, reference_key(p["reference"]) or ("", 0),
                               p["longitude"], p["latitude"]))
    return places


# ************** The harbours

# The grid the entrance lights are found in: cells of so many degrees, the eight around a cell reaching more than the
# entrance_within of the harbours at the latitudes harbours are
ENTRANCE_CELL = 0.03


def entrance_index(ranked):
    """
    The lights a harbour's entrance light may be, by their cell: the lit, not the cardinal marks. ranked: the places
    of each collection of entrance_lights, in their order of preference, a lighthouse before a navigational light; a
    list of places alone is one collection. Each kept as (rank, place).
    """
    if ranked and isinstance(ranked[0], dict):
        ranked = [ranked]

    cells = {}

    for rank, places in enumerate(ranked):
        for place in places:
            if place["description"] and " card " not in f" {place['description']}":
                key = (int((place["latitude"] + 90) / ENTRANCE_CELL), int((place["longitude"] + 180) / ENTRANCE_CELL))
                cells.setdefault(key, []).append((rank, place))

    return cells


def entrance_named(place, words):
    """Whether a light's name says it is a harbour's entrance's: a word of words in any of its names."""
    names = [place.get("name", "")] + list(place.get("names", []))
    return any(folded(w) in words for name in names for w in index_words(name, None))


def entrance_light(cells, latitude, longitude, within, words=()):
    """
    A harbour's entrance light (the user, 2026-12-19) within so many metres of its middle, None if none: a light of
    the first collection that has one there, a lighthouse before a navigational light; of them, one whose name says it
    is an entrance's (words) before the others; then the nearest.
    """
    wanted = {folded(w) for w in words}
    row, column = int((latitude + 90) / ENTRANCE_CELL), int((longitude + 180) / ENTRANCE_CELL)
    near = [e for r in (row - 1, row, row + 1) for c in (column - 1, column, column + 1) for e in cells.get((r, c), [])]
    ranked = []

    for n, (rank, place) in enumerate(near):
        metres = metres_between((latitude, longitude), (place["latitude"], place["longitude"]))

        if metres <= within:
            ranked.append((rank, not entrance_named(place, wanted), metres, n, place))

    return min(ranked)[4] if ranked else None


def harbour_text(collection, group):
    """
    A harbour's description: what it is, the first of the collection's kind_words its group's tags have, then its VHF
    channel and its berths where the map knows them; at most the field's length.
    """
    word = next((w for tag, w in collection.kind_words for e in group if has_tag(e["tags"], tag)), "Harbour")
    channel = next((e["tags"][k] for k in collection.radio_tags for e in group if e["tags"].get(k)), "")
    berths = next((e["tags"]["capacity"] for e in group if re.match(r"^\d+$", e["tags"].get("capacity", ""))), "")
    channel = re.sub(r"[^0-9A-Za-z/,;. -]", "", unidecode(channel)).strip()[:10]
    text = word + (f" VHF {channel}" if channel else "") + (f" {berths} berths" if berths else "")
    return word, text[:DESCRIPTION_LENGTH]


def flat_key(text):
    """A text as the index holds it, its words run together as written: Port Vell is portvell."""
    return index_key(re.sub(r"[^A-Za-z0-9]", "", unidecode(text)))


def town_words(name, collection):
    """A name without the words for a harbour and the small words (place_words, filler_words): Marina Badalona is
    Badalona, Club de Vela Port d'Andratx is Andratx."""
    place = {folded(w) for w in collection.place_words}
    filler = {folded(w) for w in collection.filler_words}
    return " ".join(w for w in index_words(name, collection) if folded(w) not in place and folded(w) not in filler)


def towns_of(group):
    """The towns near a group's elements, as (name, kind, metres), each once, the nearest first."""
    nearest = {}

    for element in group:
        for name, kind, metres in element.get("towns", []):
            name = re.sub(r"\s+", " ", re.sub(r"[^ -~]", "", unidecode(name))).strip()

            if name and (name not in nearest or metres < nearest[name][2]):
                nearest[name] = (name, kind, metres)

    return sorted(nearest.values(), key=lambda t: (t[2], t[0]))


def harbour_name(collection, name, towns):
    """
    A harbour's name as the town it is of (the user, 2026-12-19): (shown, town), the town the name is, or "" where it
    is none. The name without the words for a harbour, or the name itself, the same as a near town's without them:
    the town, the nearest that is; Marina Badalona is Badalona, Club de Vela Port d'Andratx is Port d'Andratx, the
    village nearer than Andratx. A name of nothing but such words, Marina, is the nearest town's. Else the name kept,
    Port Vell, of no town.
    """
    own = flat_key(town_words(name, collection))

    for town, _, _ in towns:
        if own and own == flat_key(town_words(town, collection)) or flat_key(name) == flat_key(town):
            return town, town

    if not own and towns:
        return towns[0][0], towns[0][0]

    return name, ""


def harbours_of(collection, elements, entrances=None):
    """
    The harbours of the collection, as dicts (decisions/collections.toml): the elements near one another one harbour,
    named as the town it is of (harbour_name); those of the same name within merge_within one; given at its entrance
    light (entrance_light, of the collections before it), else at its middle; described by harbour_text. Found by the
    town and its kind, badalonamarina, or by the name as written and the nearest town before it, portvell and
    barcelonaportvel; and by the names on the map as written.
    """
    harbours = []

    for group in groups([e for e in elements if taken(collection, e)], collection.same_place):
        group.sort(key=lambda e: (not ascii_name(e["tags"], collection), e["type"] != "way", e["id"]))
        names = [ascii_name(e["tags"], collection) for e in group if ascii_name(e["tags"], collection)]
        towns = towns_of(group)
        shown, town = harbour_name(collection, names[0], towns) if names else ("", "")
        harbours.append({"group": group, "shown": shown, "town": town, "towns": towns, "names": names,
                         "lat": sum(e["lat"] for e in group) / len(group),
                         "lon": sum(e["lon"] for e in group) / len(group)})

    # Those of the same name within merge_within: one harbour (the user, 2026-12-19: one Port d'Andratx)
    merged = []
    by_name = {}

    for harbour in harbours:
        by_name.setdefault(folded(harbour["shown"]) if harbour["shown"] else id(harbour), []).append(harbour)

    for same in by_name.values():
        merged += groups(same, collection.merge_within) if collection.merge_within else [[h] for h in same]

    places = []

    for together in merged:
        group = [e for h in together for e in h["group"]]
        first = together[0]
        names = list(dict.fromkeys(n for h in together for n in h["names"]))
        word, description = harbour_text(collection, group)
        latitude = sum(h["lat"] for h in together) / len(together)
        longitude = sum(h["lon"] for h in together) / len(together)
        # An anchorage has no entrance: given where it is
        open_water = word in collection.open_kinds
        light = None if open_water else entrance_light(entrances or {}, latitude, longitude,
                                                       collection.entrance_within, collection.entrance_words)
        latitude, longitude = (light["latitude"], light["longitude"]) if light else (latitude, longitude)
        unnamed = word if " " not in word else collection.unnamed
        kind = word.split()[0]
        nearest = first["towns"][0][0] if first["towns"] else ""

        # Found by the town's own words and the kind, andratxmarina, then by the town as written
        # Seen near alone, found by no name: the anchorages (the user, 2026-12-19)
        unindexed = word in collection.unindexed_kinds

        if unindexed:
            key_texts = []
        elif first["town"]:
            key_texts = [(town_words(first["town"], collection) or first["town"]) + kind, first["town"]] + names
        elif first["shown"]:
            key_texts = [first["shown"]] + ([nearest + first["shown"]] if nearest else []) + names
        else:
            key_texts = []

        found_by = [n for e in group for n in names_of(e["tags"], collection)]
        places.append({"name": first["shown"] or position_name(latitude, longitude, unnamed),
                       "names": list(dict.fromkeys(found_by)), "description": description, "reference": "",
                       "named": not unindexed and (bool(first["shown"]) or collection.index_unnamed),
                       "key_texts": list(dict.fromkeys(key_texts)), "town": first["town"],
                       "latitude": round(latitude, 7), "longitude": round(longitude, 7),
                       "osm": f"{group[0]['type']}/{group[0]['id']}", "wikidata": group[0]["tags"].get("wikidata", ""),
                       "light_from": "entrance" if light else "middle"})

    places.sort(key=lambda p: (p["longitude"], p["latitude"]))
    return places


def position_name(latitude, longitude, word="Light"):
    """The name of a place that has none: Light 54N132W, what it is and its whole degrees."""
    return (f"{word} {int(abs(latitude)):d}{'N' if latitude >= 0 else 'S'}"
            f"{int(abs(longitude)):d}{'E' if longitude >= 0 else 'W'}")


def index_key(text):
    """A name as the device's index holds it (Index::sanitise): letters without case, digits, - / ., the first 16."""
    return "".join(c.lower() for c in text[:NAME_LENGTH] if c.isascii() and (c.isalnum() or c in "-/."))


def name_key(name, collection):
    """
    The key a name is indexed by: its own words (own_name), as the device's index holds them; the spaces and
    apostrophes out before the first 16 are taken, so that a long name keeps its letters ("Saint Vaast Hougue" is
    saintvaasthougue, not saintvaasthoug, which typing the whole name would miss).
    """
    text = re.sub(r"(?<!\d)[./-]|[./-](?!\d)", "", own_name(name, collection))
    return index_key(re.sub(r"[^A-Za-z0-9./-]", "", text))


def unique_names(places, collection=None):
    """
    Each place's name cut to the field, and its key in the index made from the whole name (name_key: "Cabo de
    Formentor" is shown "Cabo de Formento" and found by formentor), as the index holds a key, its first 16. Both made
    unique as the device makes a waypoint's name (WaypointLibrary::uniqueName), against the keys before it, the
    Admiralty numbers of all and the places' reserved names: -2, -3 ... added to the name and the key, each cut short
    where it must. A name the index cannot hold becomes the number's, found by nothing but its Admiralty number.

    Not by the WP<number> (the user, 2026-12-24): a place's number is never used, and changes whenever the collection
    is made again; the Admiralty number is how a known light is looked for. Where two places would have the same name,
    the one preferred takes it plain, the other the suffix: a harbour at an entrance light, so on the coast, before one
    without (the user, 2026-12-24: a coastal harbour before an inland one of the same name); else the first in order.
    """
    references = [index_key(place.get("reference", "")) for place in places]
    numbers = {r for r in references if r}
    taken_keys = {index_key(r) for r in RESERVED_NAMES}
    numbered = list(enumerate(places, start=1))
    numbered.sort(key=lambda n: (n[1].get("light_from") == "middle", n[0]))

    # A key is taken by a name before it, or by another place's Admiralty number; a place named by its own number,
    # having no other name, takes its number plain (E0200, not E0200-2)
    def taken(key, own):
        return key in taken_keys or (key in numbers and key != own)

    for number, place in numbered:
        own = references[number - 1]
        # A place with no name of its own is found by its number alone where the collection says so
        # A harbour's keys are given as written (key_texts); the others' made of the name
        texts = place.get("key_texts")
        main = flat_key(texts[0]) if texts else name_key(place["name"], collection)
        held = main[:NAME_LENGTH] if place.get("named", True) and (texts is None or texts) else ""
        shown = place["name"][:NAME_LENGTH].rstrip() if held or not place.get("named", True) else f"WP{number}"
        base = held or index_key(shown)
        name, key, suffix = shown, base, 2

        while held and taken(key, own) and shown != f"WP{number}":
            ending = f"-{suffix}"
            name = shown[:NAME_LENGTH - len(ending)] + ending
            key = base[:NAME_LENGTH - len(ending)] + ending
            suffix += 1

        place["name"], place["key"] = name, key if held or place.get("named", True) else ""

        if place["key"]:
            taken_keys.add(key)

    # Then the other names each place is found by, where no place has the key already: the first keeps it
    for place in places:
        place["keys"] = [place["key"]] if place["key"] else []

        texts = place.get("key_texts")
        others = [flat_key(t) for t in texts[1:]] if texts is not None else [name_key(n, collection)
                                                                          for n in place.get("names", [])]

        for other in others:
            key = other[:NAME_LENGTH]

            if key and not taken(key, "") and key not in place["keys"]:
                place["keys"].append(key)
                taken_keys.add(key)

    # Last, its Admiralty number, where no place before it has the same
    numbers_given = set()

    for place, reference in zip(places, references):
        # Not where another place is named by it already
        held_here = reference in place["keys"]

        if reference and reference not in numbers_given and (held_here or reference not in taken_keys):
            place["keys"] += [] if held_here else [reference]
            numbers_given.add(reference)

    return places


def read_snapshot(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def waypoints(collection, snapshot_path, lights_path=None, built=None):
    """
    The header and the records of the collection's waypoint file, and its places, for the checks; the lights the map
    does not show from the Wikidata snapshot at lights_path, if any. built: the places of the collections made before
    it, by name, for its beside and its entrance lights.
    """
    built = built or {}
    elements = read_snapshot(snapshot_path)

    if collection.entrance_lights:
        entrances = entrance_index([built.get(name, []) for name in collection.entrance_lights])
        found = harbours_of(collection, elements, entrances)
    else:
        beside = beside_index(built[collection.beside]) if collection.beside in built else None
        found = places_of(collection, elements, read_lights(lights_path), beside)

    places = unique_names(found, collection)
    header = LAYOUT.new_header(num_slots=len(places), num_deleted=0, next_number=len(places) + 1,
                               write_mark_device_high=0, write_mark_device_low=0, write_mark_boot=0)
    records = []

    for slot, place in enumerate(places):
        location = location_of(place["latitude"], place["longitude"])
        records.append(LAYOUT.record(slot=slot, number=slot + 1, name=place["name"],
                                     description=place["description"], location_hash=location_hash(*location),
                                     latitude=place["latitude"], longitude=place["longitude"], location=location,
                                     provenance=PROVENANCE_COLLECTION, deleted=0, route_only=0,
                                     creator_device_high=0, creator_device_low=0, creator_boot=0,
                                     creator_sequence=(slot + 1) & 0xFFFF, version=1, changed_device_high=0,
                                     changed_device_low=0, changed_boot=0))

    return header, records, places


# ************** The collection as a table, for the licences

# The columns of a collection's CSV: the waypoint file's fields a navigator reads, and where each place came from
CSV_COLUMNS = ("number", "name", "light", "admiralty", "latitude", "longitude", "location_hash", "light_from", "osm",
               "wikidata", "found_by")


def csv_text(records, places):
    """
    The collection as CSV, UTF-8, a header line and a place a line, in the order of its slots: the database the
    waypoint file is made of, in a form any program reads, as the ODbL asks of a derived database (the user,
    2026-12-18). found_by: the names it is found by, ";" between them.
    """
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(CSV_COLUMNS)

    for record, place in zip(records, places):
        writer.writerow([record.number, record.name, record.description, place["reference"],
                         f"{record.latitude:.7f}", f"{record.longitude:.7f}", record.location_hash,
                         place["light_from"], place["osm"], place["wikidata"], ";".join(place["names"])])

    return out.getvalue()
