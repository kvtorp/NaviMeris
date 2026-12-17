"""
collections_osm: the area takes what lies in the Mediterranean and leaves the seas around it; the descriptions are
written as the charts write them, and shortened in the order decided; a building and its light are one place, two
lights at one place two. python -m unittest discover tests
"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "NaviFication"))

import generate_formats  # noqa: E402

generate_formats.main()

import collections_osm as co  # noqa: E402
from navification.load import load  # noqa: E402

LIGHTS = next(c for c in load(os.path.join(HERE, "NaviFication")).collections if c.name == "med_lights")


def element(number, latitude, longitude, **tags):
    return {"type": "node", "id": number, "lat": latitude, "lon": longitude,
            "tags": {k.replace("__", ":"): v for k, v in tags.items()}}


class Area(unittest.TestCase):

    def test_inside(self):
        for name, latitude, longitude in [("Europa Point, Gibraltar", 36.11, -5.345), ("Tarifa", 36.001, -5.61),
                                          ("Valletta", 35.90, 14.52), ("Port Said", 31.26, 32.30),
                                          ("Cape Sounion", 37.65, 24.02), ("Trieste", 45.66, 13.75),
                                          ("Gelibolu side of Saros", 40.45, 26.50), ("Alexandria", 31.21, 29.88),
                                          ("Ceuta", 35.90, -5.28), ("Marseille", 43.30, 5.36)]:
            self.assertTrue(LIGHTS.contains(latitude, longitude), name)

    def test_outside(self):
        for name, latitude, longitude in [("Cadiz", 36.53, -6.30), ("Asilah, Atlantic Morocco", 35.47, -6.04),
                                          ("Istanbul", 41.01, 28.98), ("Sea of Marmara", 40.70, 28.00),
                                          ("Black Sea", 43.0, 34.0), ("Ismailia, Suez Canal", 30.60, 32.27),
                                          ("Biscay", 43.5, -1.6), ("Lake Garda", 45.65, 10.68),
                                          ("Lake Geneva", 46.40, 6.50)]:
            self.assertFalse(LIGHTS.contains(latitude, longitude), name)


class Descriptions(unittest.TestCase):

    def test_a_group_flashing_light(self):
        light = {"character": "Fl", "group": "2", "colour": "white", "period": "12", "height": "35", "range": "15"}
        self.assertEqual(co.describe([light], "E2070", False), "Fl(2)W 12s 35m 15M E2070")

    def test_sectors_of_one_character(self):
        lights = [{"character": "Fl", "group": "3", "colour": c, "period": "15", "height": "28", "range": r}
                  for c, r in (("green", "17"), ("white", "22"), ("red", "18"))]
        self.assertEqual(co.describe(lights, "", False), "Fl(3)WRG 15s 28m 22/18/17M")

    def test_aero_and_unlit(self):
        aero = {"character": "Mo", "group": "U", "colour": "green", "period": "9", "category": "aero"}
        self.assertEqual(co.describe([aero], "", False), "Aero Mo(U)G 9s")
        self.assertEqual(co.describe([aero], "", True), "Unlit Aero Mo(U)G 9s")
        self.assertEqual(co.describe([], "", True), "Unlit")
        self.assertEqual(co.describe([], "E1", False), "")

    def test_shortened_height_first_then_ranges(self):
        lights = [{"character": "Al.Fl", "group": "2+1", "colour": "white;red", "period": "30", "height": "120",
                   "range": "24"}, {"character": "Oc", "group": "3", "colour": "green", "period": "10",
                                    "height": "120", "range": "12"}]
        # In full, 49 characters: the heights go first, then the ranges, and the Admiralty number does not fit
        self.assertEqual(co.describe(lights, "E1234.56", False), "Al.Fl(2+1)WR 30s + Oc(3)G 10s")

    def test_numbers_as_charts_write_them(self):
        light = {"character": "Iso", "colour": "white", "period": "4.0", "range": "8,5"}
        self.assertEqual(co.describe([light], "", False), "IsoW 4s 8.5M")


class Places(unittest.TestCase):

    def test_a_building_and_its_light_are_one(self):
        building = element(1, 36.0, 14.0, man_made="lighthouse", name="Ras il-Wardija")
        light = element(2, 36.0003, 14.0003, seamark__type="light_major", seamark__light__character="Fl",
                        seamark__light__colour="white", seamark__light__period="5", seamark__light__reference="E 9")
        places = co.places_of(LIGHTS, [building, light])
        self.assertEqual([(p["name"], p["description"]) for p in places], [("Ras il-Wardija", "FlW 5s E9")])

    def test_two_lights_at_one_place_stay_two(self):
        front = element(1, 36.0, 14.0, seamark__type="light_major", seamark__light__character="Q",
                        seamark__light__colour="red", seamark__name="Front")
        rear = element(2, 36.0005, 14.0, seamark__type="light_major", seamark__light__character="Oc",
                       seamark__light__colour="red", seamark__light__period="4", seamark__name="Rear")
        self.assertEqual(len(co.places_of(LIGHTS, [front, rear])), 2)

    def test_the_same_light_twice_is_one(self):
        tags = dict(seamark__type="lighthouse", seamark__light__character="Fl", seamark__light__colour="white",
                    seamark__light__period="10")
        self.assertEqual(len(co.places_of(LIGHTS, [element(1, 36.0, 14.0, **tags),
                                                   element(2, 36.0002, 14.0, **tags)])), 1)

    def test_far_apart_stays_apart_and_ruins_are_left_out(self):
        tags = dict(seamark__type="light_major", seamark__light__character="Fl", seamark__light__colour="white")
        ruin = element(3, 37.0, 15.0, man_made="lighthouse", ruins="yes")
        self.assertEqual(len(co.places_of(LIGHTS, [element(1, 36.0, 14.0, **tags), element(2, 36.01, 14.0, **tags),
                                                   ruin])), 2)

    def test_a_nameless_building_without_a_light_is_left_out(self):
        nameless = element(1, 36.0, 14.0, man_made="lighthouse")
        named = element(2, 37.0, 15.0, man_made="lighthouse", name="Faro")
        seamark = element(3, 38.0, 16.0, man_made="lighthouse", seamark__type="light_major")
        self.assertEqual([p["name"] for p in co.places_of(LIGHTS, [nameless, named, seamark])], ["Faro", "Light"])

    def test_location_as_the_device_makes_it(self):
        x, y, z = co.location_of(45.0, 0.0)
        self.assertAlmostEqual(x * x + y * y + z * z, 1.0, places=15)
        self.assertLess(z / x, 1.0)     # the geocentric latitude is below the geodetic


if __name__ == "__main__":
    unittest.main()
