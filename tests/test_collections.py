"""
collections_osm and collection_index: the descriptions written in the compact form of the charts, and shortened in the
order decided; only what shows a light taken; a building and its light one place, two lights at one place two; the
words for lighthouse out of the names, the names unique; the index built as the device builds it.
python -m unittest discover tests
"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "NaviFication"))

import generate_formats  # noqa: E402

generate_formats.main()

import collection_index as ci  # noqa: E402
import collections_osm as co  # noqa: E402
import location_index as li  # noqa: E402
from navification.location_hash import location_hash  # noqa: E402
from navification.load import load  # noqa: E402

DEFINED = {c.name: c for c in load(os.path.join(HERE, "NaviFication")).collections}
LIGHTS = DEFINED["lights"]
AIDS = DEFINED["aids"]
HARBOURS = DEFINED["harbours"]


def element(number, latitude, longitude, **tags):
    return {"type": "node", "id": number, "lat": latitude, "lon": longitude,
            "tags": {k.replace("__", ":"): v for k, v in tags.items()}}


class Descriptions(unittest.TestCase):

    def test_a_group_flashing_light(self):
        light = {"character": "Fl", "group": "2", "colour": "white", "period": "12", "height": "35", "range": "15"}
        self.assertEqual(co.describe([light], "E2070"), "Fl(2)W.12s35m15M E2070")

    def test_sectors_of_one_character(self):
        lights = [{"character": "Fl", "group": "3", "colour": c, "period": "15", "height": "28", "range": r}
                  for c, r in (("green", "17"), ("white", "22"), ("red", "18"))]
        self.assertEqual(co.describe(lights, ""), "Fl(3)WRG.15s28m22/18/17M")

    def test_aero_and_a_fixed_light(self):
        aero = {"character": "Mo", "group": "U", "colour": "green", "period": "9", "category": "aero"}
        self.assertEqual(co.describe([aero], ""), "Aero Mo(U)G.9s")
        self.assertEqual(co.describe([{"character": "F", "colour": "red"}], ""), "FR")
        self.assertEqual(co.describe([], "E1"), "")

    def test_shortened_height_first_then_ranges(self):
        lights = [{"character": "Al.Fl", "group": "2+1", "colour": "white;red", "period": "30", "height": "120",
                   "range": "24"}, {"character": "Oc", "group": "3", "colour": "green", "period": "10",
                                    "height": "120", "range": "12"}]
        # In full, 43 characters, without the heights 35: the ranges go too, and the Admiralty number does not fit
        self.assertEqual(co.describe(lights, "E1234.56"), "Al.Fl(2+1)WR.30s + Oc(3)G.10s")

    def test_numbers_as_charts_write_them(self):
        light = {"character": "Iso", "colour": "white", "period": "4.0", "range": "8,5"}
        self.assertEqual(co.describe([light], ""), "IsoW.4s8.5M")


class Names(unittest.TestCase):

    def test_names_shown_as_on_file_without_the_lighthouse(self):
        shown = lambda name: co.without_lighthouse(name, LIGHTS)
        self.assertEqual(shown("Faro de Vidio"), "Vidio")
        self.assertEqual(shown("Far d'Alcanada"), "Alcanada")
        self.assertEqual(shown("Cabo de Formentor"), "Cabo de Formentor")
        self.assertEqual(shown("Cabo Trafalgar Lighthouse"), "Cabo Trafalgar")
        self.assertEqual(shown("Faro"), "")

    def test_names_indexed_by_what_is_their_own(self):
        own = lambda name: co.own_name(name, LIGHTS)
        self.assertEqual(own("Cabo de Formentor"), "Formentor Cabo")
        self.assertEqual(own("Far de Isla Tarifa"), "Tarifa Isla")
        self.assertEqual(own("Isola del Faro"), "Isola")
        self.assertEqual(own("Sant'Antioco"), "Sant'Antioco")
        self.assertEqual(own("Bishop Rock"), "Bishop Rock")
        self.assertEqual(own("de la"), "de la")
        self.assertEqual(co.name_key("Cabo de Formentor", LIGHTS), "formentorcabo")

    def test_names_indexed_without_marks_or_the_arabic_cape(self):
        key = lambda name: co.name_key(name, LIGHTS)
        self.assertEqual(key("Ras el Hadd"), "haddras")
        self.assertEqual(key("Ra's al Hadd"), "haddras")
        self.assertEqual(key("Ra's-e Nay Band"), "naybandras")
        self.assertEqual(key("St. John's Point"), "stjohnspoint")
        self.assertEqual(key("Pta. de Teno"), "tenopta")
        self.assertEqual(key("Far d'Alcanada"), "alcanada")
        self.assertEqual(key("Saint-Vaast-la-Hougue"), "saintvaasthougue")
        self.assertEqual(key("A0665.8"), "a0665.8")

    def test_names_unique_as_the_index_sees_them(self):
        places = [{"name": n} for n in ("Vidio", "VIDIO", "Vidio-2", "WP1", "Origin", "Sixteen letters!", "Sixteen letters?")]
        unique = co.unique_names(places, LIGHTS)
        self.assertEqual([p["name"] for p in unique],
                         ["Vidio", "VIDIO-2", "Vidio-2", "WP1", "Origin-2", "Sixteen letters!", "Sixteen letter-2"])
        self.assertEqual(len({p["key"] for p in unique}), len(unique))

    def test_found_by_the_admiralty_number_not_the_waypoint_number(self):
        places = [{"name": "Formentor", "reference": "E0300"}, {"name": "Punta Nati", "reference": "E0332"},
                  {"name": "E0300"}]
        unique = co.unique_names(places, LIGHTS)
        self.assertEqual([p["keys"] for p in unique[:2]], [["formentor", "e0300"], ["natipunta", "e0332"]])
        # A name that is another light's Admiralty number gives way to it
        self.assertEqual(unique[2]["name"], "E0300-2")

    def test_a_light_named_by_its_own_number_keeps_it_plain(self):
        # Valencia's light has no name on the map but its number, E0200: it was shown E0200-2, giving way to itself
        places = [{"name": "E0200", "reference": "E0200"}, {"name": "E0200", "reference": "E0200"},
                  {"name": "Sagunto", "reference": "E0200"}]
        unique = co.unique_names(places, LIGHTS)
        self.assertEqual([p["name"] for p in unique], ["E0200", "E0200-2", "Sagunto"])
        self.assertEqual([p["keys"] for p in unique], [["e0200"], ["e0200-2"], ["sagunto"]])

    def test_a_harbour_at_an_entrance_light_takes_the_name_before_one_inland(self):
        places = [{"name": "Lakeside Marina", "light_from": "middle"},
                  {"name": "Lakeside Marina", "light_from": "entrance"}]
        unique = co.unique_names(places, LIGHTS)
        self.assertEqual([p["name"] for p in unique], ["Lakeside Marin-2", "Lakeside Marina"])

    def test_found_by_its_own_names_and_the_english_and_the_building(self):
        light = element(1, 40.089, 4.0922, seamark__type="light_major", seamark__name="Cabo de Caballeria",
                        seamark__light__reference="E 0350", name__pl="Przyladek Cavalleria")
        building = element(2, 40.0890, 4.0923, man_made="lighthouse", name="Far de Cavalleria",
                           name__en="Cavalleria Lighthouse")
        places = co.unique_names(co.places_of(LIGHTS, [light, building]), LIGHTS)
        self.assertEqual([(p["name"], p["keys"]) for p in places],
                         [("Cabo de Caballer", ["caballeriacabo", "cavalleria", "e0350"])])

    def test_a_light_without_a_name_is_named_by_its_position(self):
        light = element(1, -38.55, -73.9, seamark__type="light_major", seamark__light__character="Fl",
                        seamark__light__colour="white")
        self.assertEqual([p["name"] for p in co.places_of(LIGHTS, [light])], ["Light 38S73W"])


class WikidataLights(unittest.TestCase):
    SPARTEL = {"id": "Q38217997", "character": ["Fl(4) W 20s"], "height": ["95"], "range": ["30", "23"],
               "admiralty": ["D2510"], "ended": False}

    def test_a_lighthouse_the_map_shows_no_light_for_takes_wikidatas(self):
        building = element(1, 35.791, -5.9237, man_made="lighthouse", name="Cap Spartel", wikidata="Q38217997")
        places = co.places_of(LIGHTS, [building], {"Q38217997": self.SPARTEL})
        self.assertEqual([(p["name"], p["description"], p["light_from"]) for p in places],
                         [("Cap Spartel", "Fl(4)W.20s95m30/23M D2510", "wikidata")])

    def test_without_wikidata_nothing(self):
        building = element(1, 35.791, -5.9237, man_made="lighthouse", name="Cap Spartel", wikidata="Q38217997")
        self.assertEqual(co.places_of(LIGHTS, [building]), [])

    def test_the_maps_light_comes_first(self):
        building = element(1, 36.0, 14.0, man_made="lighthouse", name="X", wikidata="Q38217997")
        light = element(2, 36.0003, 14.0003, seamark__type="light_major", seamark__light__character="Q",
                        seamark__light__colour="white")
        places = co.places_of(LIGHTS, [building, light], {"Q38217997": self.SPARTEL})
        self.assertEqual([(p["description"], p["light_from"]) for p in places], [("QW", "map")])

    def test_characters_read_as_the_charts_write_them(self):
        light = lambda text, **more: co.wikidata_light(dict({"character": [text]}, **more))
        self.assertEqual(light("Iso WRG 8s"), [{"character": "Iso", "colour": "white;red;green", "period": "8"}])
        self.assertEqual(light("Fl W 10s (current)")[0]["period"], "10")
        self.assertEqual(light("Al.Fl WR 10s")[0]["character"], "Al.Fl")
        self.assertEqual(light("F R"), [{"character": "F", "colour": "red"}])

    def test_dark_ended_and_unreadable_left_out(self):
        for text in ("Exting", "decorative light", "was Fl W 30s", "W Fl 15s", "Fi W 20s", "単閃白光",
                     "high light: F W (not in use)"):
            self.assertEqual(co.wikidata_light({"character": [text]}), [], text)

        self.assertEqual(co.wikidata_light(dict(self.SPARTEL, ended=True)), [])


class Table(unittest.TestCase):

    def test_the_collection_as_csv(self):
        # The database of the waypoint file, for the ODbL: a header line, then each place with where it came from
        import csv
        import io
        building = element(1, 35.791, -5.9237, man_made="lighthouse", name="Cap Spartel", wikidata="Q38217997")
        import json
        import tempfile

        with tempfile.TemporaryDirectory() as folder:
            snapshot, lights = os.path.join(folder, "map.json"), os.path.join(folder, "lights.json")

            for path, contents in ((snapshot, [building]), (lights, [WikidataLights.SPARTEL])):
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(contents, f)

            _, records, places = co.waypoints(LIGHTS, snapshot, lights)

        rows = list(csv.reader(io.StringIO(co.csv_text(records, places))))
        self.assertEqual(tuple(rows[0]), co.CSV_COLUMNS)
        self.assertEqual(rows[1][:4], ["1", "Cap Spartel", "Fl(4)W.20s95m30/23M D2510", "D2510"])
        self.assertEqual(rows[1][7:10], ["wikidata", "node/1", "Q38217997"])


class Places(unittest.TestCase):

    def test_a_building_and_its_light_are_one(self):
        building = element(1, 36.0, 14.0, man_made="lighthouse", name="Ras il-Wardija")
        light = element(2, 36.0003, 14.0003, seamark__type="light_major", seamark__light__character="Fl",
                        seamark__light__colour="white", seamark__light__period="5", seamark__light__reference="E 9")
        places = co.places_of(LIGHTS, [building, light])
        self.assertEqual([(p["name"], p["description"]) for p in places], [("Ras il-Wardija", "FlW.5s E9")])

    def test_two_lights_at_one_place_stay_two(self):
        front = element(1, 36.0, 14.0, seamark__type="light_major", seamark__light__character="Q",
                        seamark__light__colour="white", seamark__name="North")
        rear = element(2, 36.0005, 14.0, seamark__type="light_major", seamark__light__character="Oc",
                       seamark__light__colour="white", seamark__light__period="4", seamark__name="South")
        self.assertEqual(len(co.places_of(LIGHTS, [front, rear])), 2)

    def test_the_same_light_twice_is_one(self):
        tags = dict(seamark__type="lighthouse", seamark__light__character="Fl", seamark__light__colour="white",
                    seamark__light__period="10")
        self.assertEqual(len(co.places_of(LIGHTS, [element(1, 36.0, 14.0, **tags),
                                                   element(2, 36.0002, 14.0, **tags)])), 1)

    def test_only_what_shows_a_light(self):
        tags = dict(seamark__type="light_major", seamark__light__character="Fl", seamark__light__colour="white")
        ruin = element(3, 37.0, 15.0, man_made="lighthouse", ruins="yes", **tags)
        out = element(4, 38.0, 16.0, seamark__status="extinguished", name="Out", **tags)
        named_building = element(5, 39.0, 17.0, man_made="lighthouse", name="Ornament")
        unknown = element(6, 40.0, 18.0, man_made="lighthouse", seamark__type="light_major")
        no_character = element(7, 41.0, 19.0, seamark__type="light_major", name="Cap Carbon")
        places = co.places_of(LIGHTS, [element(1, 36.0, 14.0, name="A", **tags),
                                       element(2, 36.01, 14.0, name="B", **tags),
                                       ruin, out, named_building, unknown, no_character])
        self.assertEqual([(p["name"], p["description"]) for p in places],
                         [("A", "FlW"), ("B", "FlW"), ("Cap Carbon", "")])

    def test_location_as_the_device_makes_it(self):
        x, y, z = co.location_of(45.0, 0.0)
        self.assertAlmostEqual(x * x + y * y + z * z, 1.0, places=15)
        self.assertLess(z / x, 1.0)     # the geocentric latitude is below the geodetic


class LocalAids(unittest.TestCase):
    """What a lighthouse is (decisions/collections.toml, the user 2026-12-18): a local aid, below 10 M, left out."""

    def kept(self, **tags):
        tags.setdefault("man_made", "lighthouse")
        return bool(co.places_of(LIGHTS, [element(1, 50.0, -5.0, name="Here", **tags)]))

    def test_harbour_lights_coloured_only_left_out(self):
        # Su-ao: minor lights the map calls lighthouses, Fl R and Fl G 8M
        self.assertFalse(self.kept(seamark__type="light_minor", seamark__light__character="Fl",
                                   seamark__light__colour="red", seamark__light__range="8"))

    def test_a_small_lighthouse_with_white_kept(self):
        # Peninnis Head, Fl W 20s 9M, tagged a minor light
        self.assertTrue(self.kept(seamark__type="light_minor", seamark__light__character="Fl",
                                  seamark__light__colour="white", seamark__light__range="9"))

    def test_a_sector_without_its_character_kept(self):
        # Le Hourdel, Oc(3) WG 12s: the white sector, 12 M, mapped without its Oc; the green, 9 M, with it
        tags = dict(seamark__type="landmark", seamark__light__1__colour="white", seamark__light__1__group="3",
                    seamark__light__1__period="12", seamark__light__1__range="12",
                    seamark__light__2__character="Oc", seamark__light__2__colour="green",
                    seamark__light__2__group="3", seamark__light__2__period="12", seamark__light__2__range="9")
        self.assertTrue(self.kept(**tags))
        lights = co.lights_of(element(1, 50.0, -5.0, **tags)["tags"])
        self.assertEqual([("Oc", "white"), ("Oc", "green")], [(l["character"], l["colour"]) for l in lights])

    def test_a_red_lighthouse_seen_from_open_water_kept(self):
        # La Jument, Fl(3) R 15s 10M
        self.assertTrue(self.kept(seamark__type="light_major", seamark__light__character="Fl",
                                  seamark__light__colour="red", seamark__light__range="10"))

    def test_steady_range_and_directional_lights_left_out(self):
        self.assertFalse(self.kept(seamark__type="light_major", seamark__light__character="Iso",
                                   seamark__light__colour="white", seamark__light__range="7"))
        self.assertFalse(self.kept(seamark__type="light_major", seamark__light__character="Fl",
                                   seamark__light__colour="white", seamark__light__category="directional"))
        self.assertFalse(self.kept(seamark__type="light_major", seamark__light__character="Fl",
                                   seamark__light__colour="white", seamark__name="Altenwerder Unterfeuer"))
        self.assertFalse(self.kept(seamark__type="beacon_cardinal", seamark__light__character="VQ",
                                   seamark__light__colour="white", seamark__light__range="8"))

    def test_seen_from_open_water_whatever_else(self):
        # Fife Ness, Iso WR 10s 21M; a strong range light too, Hoy Low
        self.assertTrue(self.kept(seamark__type="light_major", seamark__light__character="Iso",
                                  seamark__light__colour="white;red", seamark__light__range="21"))
        self.assertTrue(self.kept(seamark__type="light_major", seamark__light__character="Iso",
                                  seamark__light__colour="white", seamark__light__range="15",
                                  seamark__light__category="lower"))


class Index(unittest.TestCase):

    def test_a_name_by_its_own_words_whole(self):
        places = co.unique_names([{"name": "Cabo de Formentor"}, {"name": "Formentor"}], LIGHTS)
        self.assertEqual([(p["name"], p["key"]) for p in places],
                         [("Cabo de Formento", "formentorcabo"), ("Formentor", "formentor")])
        records = [co.LAYOUT.record(slot=n, number=n + 1, name=p["name"], description="", location_hash="",
                                    latitude=0.0, longitude=0.0, location=(1.0, 0.0, 0.0), provenance=5, deleted=0,
                                    route_only=0, creator_device_high=0, creator_device_low=0, creator_boot=0,
                                    creator_sequence=n + 1, version=1, changed_device_high=0, changed_device_low=0,
                                    changed_boot=0) for n, p in enumerate(places)]
        tree = ci.tree_of(records, [p["keys"] for p in places])
        self.assertEqual((tree.lookup("formentorcabo"), tree.lookup("formentor"), tree.lookup("wp2")), (0, 1, None))

    def test_as_the_device_builds_it(self):
        tree = ci.Tree()
        tree.add("Deneb", 1)
        tree.add("Denebola", 2)
        tree.add("deneb", 3)        # the same name, without case: keeps its value, not counted again
        tree.add("  ", 4)           # nothing the index holds: never added
        self.assertEqual((len(tree.parents), tree.matches), (9, 2))
        self.assertEqual((tree.lookup("DENEB"), tree.lookup("Denebola"), tree.lookup("Dene")), (1, 2, None))
        self.assertEqual(tree.children[0][ci.edges_of("d")[0]], 1)
        self.assertEqual(ci.edges_of("a-Z/9."), [0, 36, 25, 37, 35, 38])

    def test_the_compact_layout_first_child_and_next_sibling(self):
        tree = ci.Tree()
        tree.add("Sirius", 1)
        tree.add("Sabik", 2)
        tree.add("Spica", 3)
        first, following = tree.links()
        s = tree.children[0][ci.edges_of("s")[0]]
        a, i, p = (tree.children[s][ci.edges_of(c)[0]] for c in "aip")
        # The root's one child; s's children in the order of their characters, a, i, p; the last with none after it
        self.assertEqual((first[0], following[s]), (s, 0))
        self.assertEqual((first[s], following[a], following[i], following[p]), (a, i, p, 0))
        self.assertEqual((tree.edges[s], tree.edges[a]), (ci.edges_of("s")[0], ci.edges_of("a")[0]))
        header, vertices = ci.index([], [])
        self.assertEqual((len(vertices), vertices[0].first, vertices[0].next), (1, 0, 0))


class LocationLists(unittest.TestCase):

    def records(self, points):
        return [co.LAYOUT.record(slot=n, number=n + 1, name=f"P{n}", description="",
                                 location_hash=location_hash(*co.location_of(*p)), latitude=p[0], longitude=p[1],
                                 location=co.location_of(*p), provenance=5, deleted=0, route_only=0,
                                 creator_device_high=0, creator_device_low=0, creator_boot=0, creator_sequence=n + 1,
                                 version=1, changed_device_high=0, changed_device_low=0, changed_boot=0)
                for n, p in enumerate(points)]

    def test_listed_from_a_length(self):
        # Listed from length 3: the shorter cells are on the way, without a list, and the tree still reaches 3
        records = self.records([(39.5, 2.4), (39.6, 2.5), (-33.9, 18.4)])
        (index_header, vertices), (lists_header, entries) = li.index(records, 3)
        depth = {0: 0}

        for vertex in vertices[1:]:
            depth[vertex.vertex] = depth[vertex.parent] + 1
            self.assertEqual(vertex.flags & 1, 1 if depth[vertex.vertex] >= 3 else 0)

        self.assertEqual(lists_header.run_count, sum(1 for v in vertices if v.flags & 1))
        mallorca = location_hash(*co.location_of(39.55, 2.45))
        self.assertEqual(li.walk(vertices, entries, mallorca, 2), [])
        self.assertIn(0, li.walk(vertices, entries, mallorca, 3))
        self.assertIn(1, li.walk(vertices, entries, mallorca))

    def test_every_length_as_before(self):
        records = self.records([(39.5, 2.4), (-33.9, 18.4)])
        (_, vertices), _ = li.index(records)
        self.assertTrue(all(v.flags & 1 for v in vertices[1:]))


class NavigationalLights(unittest.TestCase):
    """The navigational lights (decisions/collections.toml, the user 2026-12-18): what the lights leave, and the cardinal
    marks."""

    def places(self, *elements, beside=()):
        return co.places_of(AIDS, list(elements), None, co.beside_index(list(beside)) if beside else None)

    def test_a_harbour_light_is_one(self):
        # Su-ao's, left out of the lights: Fl R 8M
        places = self.places(element(1, 24.6, 121.9, seamark__type="light_minor", seamark__name="Su-ao N",
                                     seamark__light__character="Fl", seamark__light__colour="red",
                                     seamark__light__range="8"))
        self.assertEqual([(p["name"], p["description"]) for p in places], [("Su-ao N", "FlR.8M")])

    def test_a_lighthouse_is_left_to_the_lights(self):
        light = element(2, 39.96, 3.21, seamark__type="lighthouse", seamark__name="Formentor",
                        seamark__light__character="Fl", seamark__light__group="4", seamark__light__colour="white",
                        seamark__light__period="20", seamark__light__range="21")
        kept = co.places_of(LIGHTS, [light])
        self.assertEqual(len(kept), 1)
        self.assertEqual(self.places(light, beside=kept), [])

    def test_buoys_but_the_cardinal_marks_left_out(self):
        lateral = element(3, 50.0, 1.0, seamark__type="buoy_lateral", seamark__light__character="Fl",
                          seamark__light__colour="green")
        self.assertEqual(self.places(lateral), [])

    def test_an_unlit_cardinal_mark_kept_by_its_quarter(self):
        places = self.places(element(4, 50.0, 1.0, seamark__type="buoy_cardinal",
                                     seamark__buoy_cardinal__category="north"))
        self.assertEqual([(p["name"], p["description"], p["named"]) for p in places],
                         [("Card N 50N1E", "N card buoy", False)])

    def test_a_lit_cardinal_mark_with_its_number_where_it_fits(self):
        # E0318.3, off Palma: E card bcn Q(3)W.10s16m5M, the number left off when it does not fit
        tags = dict(seamark__type="beacon_cardinal", seamark__beacon_cardinal__category="east",
                    seamark__light__character="Q", seamark__light__group="3", seamark__light__colour="white",
                    seamark__light__period="10", seamark__light__height="16", seamark__light__range="5",
                    seamark__light__reference="E 0318.3")
        places = self.places(element(6, 39.5, 2.6, **tags))
        self.assertEqual(places[0]["description"], "E card bcn Q(3)W.10s16m5M")

    def test_a_light_without_a_name_found_by_its_number_alone(self):
        places = co.unique_names(self.places(element(5, 36.1, -5.4, seamark__type="light_minor",
                                                     seamark__light__character="Q", seamark__light__colour="red")),
                                 AIDS)
        self.assertEqual((places[0]["name"], places[0]["keys"]), ("Light 36N5W", []))


class Harbours(unittest.TestCase):
    """The harbours of refuge (decisions/collections.toml, the user 2026-12-18): at their entrance light."""

    def test_a_marina_at_its_entrance_light(self):
        marina = element(10, 39.5000, 2.6000, leisure="marina", name="Club Nautico Arenal", vhf="9", capacity="300")
        light = {"name": "Arenal", "description": "Fl(2)R.6s", "latitude": 39.5050, "longitude": 2.6010}
        cardinal = {"name": "Card S", "description": "S card buoy", "latitude": 39.5001, "longitude": 2.6001}
        places = co.harbours_of(HARBOURS, [marina], co.entrance_index([light, cardinal]))
        self.assertEqual([(p["name"], p["description"], p["latitude"], p["longitude"], p["light_from"])
                          for p in places],
                         [("Club Nautico Arenal", "Marina VHF 9 300 berths", 39.505, 2.601, "entrance")])

    def test_far_from_any_light_at_its_middle(self):
        harbour = element(11, 39.5, 2.6, seamark__type="harbour", seamark__harbour__category="fishing",
                          name="Portitxol")
        light = {"name": "Far", "description": "FlW", "latitude": 39.6, "longitude": 2.6}
        places = co.harbours_of(HARBOURS, [harbour], co.entrance_index([light]))
        self.assertEqual([(p["description"], p["latitude"], p["light_from"]) for p in places],
                         [("Fishing hbr", 39.5, "middle")])

    def test_a_marina_and_its_harbour_are_one(self):
        places = co.harbours_of(HARBOURS, [element(12, 39.5, 2.6, leisure="marina", name="Port d'Andratx"),
                                           element(13, 39.5005, 2.6005, seamark__type="harbour")])
        self.assertEqual([(p["name"], p["description"]) for p in places], [("Port d'Andratx", "Marina")])

    def test_an_anchorage_where_it_is_and_found_by_no_name(self):
        # The user, 2026-12-19: not every anchorage in the name index; seen in Nearby, near a light it has no entrance
        light = {"name": "Dragonera", "description": "Fl(2)W.7.5s", "latitude": 39.5850, "longitude": 2.3200}
        places = co.unique_names(co.harbours_of(HARBOURS, [element(15, 39.58, 2.33, seamark__type="anchorage",
                                                                   name="Cala en Basset")],
                                                co.entrance_index([light])), HARBOURS)
        self.assertEqual([(p["name"], p["latitude"], p["light_from"], p["keys"]) for p in places],
                         [("Cala en Basset", 39.58, "middle", [])])

    def test_a_marina_without_a_name(self):
        places = co.unique_names(co.harbours_of(HARBOURS, [element(14, 39.9, 3.1, leisure="marina")]), HARBOURS)
        self.assertEqual((places[0]["name"], places[0]["description"], places[0]["keys"]),
                         ("Marina 39N3E", "Marina", []))

    def test_named_as_its_town(self):
        marina = dict(element(16, 41.44, 2.25, leisure="marina", name="Marina Badalona"),
                      towns=[["Badalona", "city", 1700], ["Montgat", "town", 4700]])
        place = co.unique_names(co.harbours_of(HARBOURS, [marina]), HARBOURS)[0]
        self.assertEqual((place["name"], place["keys"][0]), ("Badalona", "badalonamarina"))

    def test_a_name_of_no_town_kept_and_found_by_the_town_too(self):
        marina = dict(element(17, 41.37, 2.18, leisure="marina", name="Port Vell"), towns=[["Barcelona", "city", 900]])
        place = co.unique_names(co.harbours_of(HARBOURS, [marina]), HARBOURS)[0]
        self.assertEqual((place["name"], place["keys"][:2]), ("Port Vell", ["portvell", "barcelonaportvel"]))

    def test_a_club_of_the_village_nearer(self):
        # Port d'Andratx, the village, is nearer than Andratx, whose own word the club's name shares too
        club = dict(element(18, 39.543, 2.385, leisure="marina", name="club de vela del Port d'Andratx"),
                    towns=[["Port d'Andratx", "village", 500], ["Andratx", "village", 4300]])
        place = co.unique_names(co.harbours_of(HARBOURS, [club]), HARBOURS)[0]
        self.assertEqual((place["name"], place["keys"][0]), ("Port d'Andratx", "andratxmarina"))

    def test_of_the_same_name_within_3_km_one(self):
        towns = [["Port d'Andratx", "village", 500]]
        marina = dict(element(19, 39.543, 2.385, leisure="marina", name="Club de Vela Port d'Andratx"), towns=towns)
        harbour = dict(element(20, 39.550, 2.380, seamark__type="harbour", name="Port d'Andratx"), towns=towns)
        places = co.harbours_of(HARBOURS, [marina, harbour])
        self.assertEqual([(p["name"], p["description"]) for p in places], [("Port d'Andratx", "Marina")])

    def test_a_lighthouse_before_a_nearer_light(self):
        # The user, 2026-12-19: Port d'Andratx at its breakwater lighthouse, not its red and green entrance lights
        lighthouse = {"name": "Andratx", "description": "Fl(3)G.9s", "latitude": 39.548, "longitude": 2.383}
        red = {"name": "Light 39N2E", "description": "FlR.5s", "latitude": 39.5435, "longitude": 2.3852}
        places = co.harbours_of(HARBOURS, [element(21, 39.543, 2.385, leisure="marina", name="Andratx Marina")],
                                co.entrance_index([[lighthouse], [red]]))
        self.assertEqual([(p["latitude"], p["light_from"]) for p in places], [(39.548, "entrance")])

    def test_a_light_named_an_entrance_before_a_nearer_one(self):
        bocana = {"name": "Bocana Puerto", "description": "FlG.5s", "latitude": 39.548, "longitude": 2.383}
        other = {"name": "Muelle", "description": "FlR.5s", "latitude": 39.5435, "longitude": 2.3852}
        places = co.harbours_of(HARBOURS, [element(22, 39.543, 2.385, leisure="marina", name="Andratx Marina")],
                                co.entrance_index([[], [other, bocana]]))
        self.assertEqual([p["latitude"] for p in places], [39.548])


if __name__ == "__main__":
    unittest.main()
