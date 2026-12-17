"""
A collection (NaviFication decisions/collections.toml): the lights of an area, made from a snapshot of OpenStreetMap
into a waypoint file, in the waypoints layout, as the device reads the navigator's own.

The places are the snapshot's elements inside the collection's area. A building (man_made=lighthouse) and a light that
are nearer than same_place metres are one place, and so are two elements that describe the same light: what is left
of a group is each distinct light in it, the building's name lent to a light that has none. A building that carries
no light is kept as a landmark, its description empty, if it has a name, or the collection takes nameless ones.

A waypoint's description is the light's character as charts and light lists abbreviate it (IHO INT 1, the Admiralty
List of Lights), with spaces, as the small screen reads it: Fl(2)W 12s 35m 15M, a group flashing two, white, every 12
seconds, 35 metres above the sea, seen 15 nautical miles. Sectors of one character run their colours together in the
order W R G and their ranges likewise: Fl(3)WRG 15s 28m 22/18/17M. Lights of different characters on one place are
joined by " + ". An aero light is marked Aero, an extinguished one Unlit. Where the description is longer than the
field, the height goes first, then the ranges, then the period; what is left is cut. The Admiralty number of the light
(seamark:light:reference) closes the description when it fits.

Names are made ASCII (unidecode), as the device shows them: the seamark name first, then the English name, then the
name; a place with none is called by its Admiralty number, or Light. The places are numbered in the order of their
Admiralty numbers, which run along the coasts, and those without one after them, west to east.
"""

import json
import math
import re

from unidecode import unidecode

from generated.formats import LAYOUTS, WAYPOINTS_DESCRIPTION_LENGTH, WAYPOINTS_PROVENANCE_COLLECTION

LAYOUT = LAYOUTS["waypoints"]
NAME_LENGTH = 16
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


def describe(lights, reference, unlit):
    """
    The description of a place's lights, at most the field's length, as the module's docstring tells; "" for none.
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
            words = ["Aero"] if "aero" in category else []
            words.append(character + colours_text(pattern["colours"]))
            words += [f"{period_text}s"] if period and period_text else []
            words += [f"{max(pattern['heights'], key=float)}m"] if height and pattern["heights"] else []
            distinct = sorted(set(pattern["ranges"]), key=float, reverse=True)
            words += ["/".join(distinct) + "M"] if ranges and distinct else []
            parts.append(" ".join(words))

        return ("Unlit " if unlit else "") + " + ".join(parts)

    if not patterns:
        return "Unlit" if unlit else ""

    length = WAYPOINTS_DESCRIPTION_LENGTH
    candidates = [text(True, True, True), text(False, True, True), text(False, False, True), text(False, False, False)]
    best = next((c for c in candidates if len(c) <= length), candidates[-1][:length])
    closing = f" {reference}" if reference else ""
    return best + closing if len(best + closing) <= length else best


def ascii_name(tags):
    for key in ("seamark:name", "name:en", "name", "int_name"):
        name = unidecode(tags.get(key, "")).strip()
        name = re.sub(r"\s+", " ", re.sub(r"[^\x20-\x7e]", "", name))

        if name:
            return name[:NAME_LENGTH].rstrip()

    return ""


def reference_of(tags):
    """The Admiralty number, as E 2070 becomes E2070; "" for none."""
    reference = tags.get("seamark:light:reference", "") or tags.get("seamark:light:1:reference", "")
    return re.sub(r"\s+", "", unidecode(reference))[:12]


def reference_key(reference):
    """The order of Admiralty numbers: the volume letter, then the number, 2061.5 before 2070."""
    match = re.match(r"^([A-Z]+)(\d+(?:\.\d+)?)", reference)
    return (match.group(1), float(match.group(2))) if match else None


def unlit(tags):
    return bool(re.search(r"extinguished|unlit|disused", tags.get("seamark:status", "") +
                          tags.get("seamark:light:status", "")))


# ************** The places

def taken(collection, element):
    tags = element.get("tags", {})
    kind = tags.get("seamark:type", "") in collection.seamark_types
    structure = collection.structures and tags.get("man_made") == "lighthouse"
    gone = any(tags.get(k) == "yes" for k in ("disused", "abandoned", "ruins", "demolished"))
    placed = element.get("lat") is not None and element.get("lon") is not None
    return (kind or structure) and not gone and placed and collection.contains(element["lat"], element["lon"])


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


def places_of(collection, elements):
    """The places of the collection: each distinct light of a group, or the building alone, as dicts."""
    places = []

    for group in groups([e for e in elements if taken(collection, e)], collection.same_place):
        group.sort(key=lambda e: (e["type"] != "node", e["id"]))
        names = [ascii_name(e["tags"]) for e in group if ascii_name(e["tags"])]
        references = [reference_of(e["tags"]) for e in group if reference_of(e["tags"])]
        lit = [e for e in group if lights_of(e["tags"])]
        seamark = any("seamark:type" in e["tags"] for e in group)

        # A building alone, without a name or a light: nothing to know it by, unless the collection takes those too
        if not (lit or names or seamark or collection.nameless_buildings):
            continue

        seen = set()
        # The group's Admiralty number, for a light or building without its own, where only one light can be meant
        lent = references[0] if references and len(lit) <= 1 else ""

        for element in lit or group[:1]:
            reference = reference_of(element["tags"]) or lent
            description = describe(lights_of(element["tags"]), reference, unlit(element["tags"]))

            if description in seen:
                continue

            seen.add(description)
            name = ascii_name(element["tags"]) or (names[0] if names else "") or reference or "Light"
            places.append({"name": name, "description": description, "reference": reference,
                           "latitude": element["lat"], "longitude": element["lon"],
                           "osm": f"{element['type']}/{element['id']}"})

    places.sort(key=lambda p: (reference_key(p["reference"]) is None, reference_key(p["reference"]) or ("", 0),
                               p["longitude"], p["latitude"]))
    return places


def read_snapshot(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def waypoints(collection, snapshot_path):
    """The header and the records of the collection's waypoint file, and its places, for the checks."""
    places = places_of(collection, read_snapshot(snapshot_path))
    header = LAYOUT.new_header(num_slots=len(places), num_deleted=0, next_number=len(places) + 1,
                               write_mark_device_high=0, write_mark_device_low=0, write_mark_boot=0)
    records = [LAYOUT.record(slot=slot, number=slot + 1, name=place["name"], description=place["description"],
                             location_hash="", latitude=place["latitude"], longitude=place["longitude"],
                             location=location_of(place["latitude"], place["longitude"]),
                             provenance=WAYPOINTS_PROVENANCE_COLLECTION, deleted=0, route_only=0,
                             creator_device_high=0, creator_device_low=0, creator_boot=0,
                             creator_sequence=(slot + 1) & 0xFFFF, version=1, changed_device_high=0,
                             changed_device_low=0, changed_boot=0)
               for slot, place in enumerate(places)]
    return header, records, places
