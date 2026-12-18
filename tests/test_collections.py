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
from navification.load import load  # noqa: E402

LIGHTS = next(c for c in load(os.path.join(HERE, "NaviFication")).collections if c.name == "lights")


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
                         ["Vidio", "VIDIO-2", "Vidio-2", "WP1-2", "Origin-2", "Sixteen letters!", "Sixteen letter-2"])
        self.assertEqual(len({p["key"] for p in unique}), len(unique))

    def test_found_by_its_own_names_and_the_english_and_the_building(self):
        light = element(1, 40.089, 4.0922, seamark__type="light_major", seamark__name="Cabo de Caballeria",
                        seamark__light__reference="E 0350", name__pl="Przyladek Cavalleria")
        building = element(2, 40.0890, 4.0923, man_made="lighthouse", name="Far de Cavalleria",
                           name__en="Cavalleria Lighthouse")
        places = co.unique_names(co.places_of(LIGHTS, [light, building]), LIGHTS)
        self.assertEqual([(p["name"], p["keys"]) for p in places],
                         [("Cabo de Caballer", ["caballeriacabo", "cavalleria"])])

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
        self.assertEqual((tree.lookup("formentorcabo"), tree.lookup("formentor"), tree.lookup("wp2")), (0, 1, 1))

    def test_as_the_device_builds_it(self):
        tree = ci.Tree()
        tree.add("Deneb", 1)
        tree.add("Denebola", 2)
        tree.add("deneb", 3)        # the same name, without case: keeps its value, not counted again
        tree.add("  ", 4)           # nothing the index holds: never added
        self.assertEqual((len(tree.parents), tree.matches), (9, 2))
        self.assertEqual((tree.lookup("DENEB"), tree.lookup("Denebola"), tree.lookup("Dene")), (1, 2, None))
        self.assertEqual(tree.next[0][ci.edges_of("d")[0]], 1)
        self.assertEqual(ci.edges_of("a-Z/9."), [0, 36, 25, 37, 35, 38])


if __name__ == "__main__":
    unittest.main()
