"""
The eclipses of Jupiter's moons, against the ones the IMCCE (Observatoire de Paris) publishes for January 2026, from its
own theory of the moons' orbits: ftp.imcce.fr/pub/ephem/satel/phenjupiter/phenE.2026. Its dates are in TT, to 0.1 minute,
of the moment half the moon is in the shadow. Needs the kernels in the source cache; the moons' is 1.1 GB, so it is
not downloaded for a test. python -m unittest discover tests
"""

import dataclasses
import os
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "NaviFication"))

import generate_formats  # noqa: E402

generate_formats.main()

from jplephem.spk import SPK  # noqa: E402
from navification.fetch import cache_folder, source_path  # noqa: E402
from navification.load import load  # noqa: E402
import eclipses  # noqa: E402

DEFINITIONS = load(os.path.join(HERE, "NaviFication"))
CACHED = all(os.path.isfile(os.path.join(cache_folder(), DEFINITIONS.sources[key].file))
             for key in (DEFINITIONS.kernel, DEFINITIONS.eclipses.kernel))

IO, EUROPA, GANYMEDE, CALLISTO = 1, 2, 3, 4
FIRST_DAY = 2461041         # 2025-12-31 noon

# January 2026: day, hour and minute TT, moon, whether it comes back
IMCCE = [
    (1, 15, 46.3, IO, False), (1, 20, 13.0, CALLISTO, False), (2, 20, 13.3, EUROPA, False),
    (3, 10, 14.9, IO, False), (3, 11, 58.7, GANYMEDE, False), (15, 21, 51.9, IO, True),
    (17, 4, 14.5, EUROPA, True), (17, 16, 20.5, IO, True), (17, 23, 15.0, GANYMEDE, True),
    (18, 18, 12.6, CALLISTO, True), (19, 10, 49.2, IO, True), (24, 6, 50.4, EUROPA, True),
    (24, 18, 15.2, IO, True), (25, 3, 14.9, GANYMEDE, True),
]
TOLERANCE = 12 / 86400      # days: half the table's last digit, 3 s, and how far the two theories differ


@unittest.skipUnless(CACHED, "the kernels are not in the source cache: python -m navification.fetch")
class Eclipses(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        with SPK.open(source_path(DEFINITIONS.kernel, DEFINITIONS)) as kernel, \
                SPK.open(source_path(DEFINITIONS.eclipses.kernel, DEFINITIONS)) as moons_kernel:
            def found(light):
                # Opposition was on 10 January: the ones close to the planet are wanted too
                decisions = dataclasses.replace(DEFINITIONS.eclipses, light=light, limb_least=1.0)
                jupiter = eclipses.Jupiter(decisions, kernel, moons_kernel, FIRST_DAY - 2, FIRST_DAY + 34)
                return eclipses.find(jupiter, FIRST_DAY, FIRST_DAY + 32)

            cls.half = found(0.5)
            cls.decided = found(DEFINITIONS.eclipses.light)

    def test_as_the_imcce(self):
        for day, hour, minute, moon, reappears in IMCCE:
            # Day 1 begins half a day after FIRST_DAY, at midnight
            date = FIRST_DAY + 0.5 + (day - 1) + (hour + minute / 60) / 24 - eclipses.TT_MINUS_UTC_DAYS
            nearest = min((e.julian_date for e in self.half if (e.moon, e.reappears) == (moon, reappears)),
                          key=lambda found: abs(found - date))
            self.assertLess(abs(nearest - date), TOLERANCE, (day, hour, minute, moon, reappears))

    def test_less_light_is_later_out_and_sooner_back(self):
        # Not every event of the one is of the other: at the planet's edge, the minutes between decide what is hidden
        for event in self.decided:
            apart = [half.julian_date - event.julian_date for half in self.half
                     if (half.moon, half.reappears) == (event.moon, event.reappears)
                     and abs(half.julian_date - event.julian_date) < 20 / 1440]

            for days in apart:
                self.assertEqual(days > 0, event.reappears)

    def test_maps(self):
        # Bits from the left: far east to far west, Jupiter between the fourth and the fifth
        edges = DEFINITIONS.eclipses.map_edges

        def drawn(**east):
            return sum(eclipses.map_places(east, edges).values())

        self.assertEqual(drawn(io=-2.0, europa=5.0, ganymede=-12.0, callisto=20.0), 0b10101010)
        # All on one side, however close: in their order, each in a place of its own
        self.assertEqual(drawn(io=-1.0, europa=-2.0, ganymede=-3.0, callisto=-3.5), 0b00001111)
        self.assertEqual(drawn(io=26.0, europa=25.0, ganymede=24.0, callisto=23.0), 0b11110000)
        self.assertEqual(drawn(io=2.0, europa=3.0, callisto=26.0), 0b10110000)

    def test_maps_show_the_one(self):
        for event in self.decided:
            lit, dark = (event.after, event.before) if event.reappears else (event.before, event.after)
            self.assertEqual((lit & dark, bin(lit ^ dark).count("1")), (dark, 1))


if __name__ == "__main__":
    unittest.main()
