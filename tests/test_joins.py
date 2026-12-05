"""
The checks that catch a record that is sound and at its own index, but holds the data of another place: the index
bounds of the generated readers, and the joins of verify.py. Run on the flash set as made, with faults planted in
memory, so nothing on disk changes. python -m unittest discover tests
"""

import dataclasses
import os
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "NaviFication"))

from generated.formats import LAYOUTS  # noqa: E402
from navification.load import load  # noqa: E402
import verify  # noqa: E402

FLASH_SET = os.path.join(HERE, "output", "flash", "1")

MOON = 4
FAST_STAR = 50       # alpha Centauri, almost 4" a year
SLOW_STAR = 8        # the slowest, 0.012" a year


@unittest.skipUnless(os.path.isfile(os.path.join(FLASH_SET, "solar.bin")), "no flash set made: navimeris.py flash")
class Joins(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.definitions = load(os.path.join(HERE, "NaviFication"))
        cls.files = {name: LAYOUTS[name].read(os.path.join(FLASH_SET, LAYOUTS[name].file))
                     for name in ("solar_ephemeris", "star_positions")}

    def joins(self, files):
        return verify.check_joins(self.definitions.checks, files, self.definitions.bodies)

    def with_records(self, name, records):
        files = dict(self.files)
        files[name] = (files[name][0], records)
        return files

    def test_as_made(self):
        self.assertEqual(self.joins(self.files), [])

    def test_day_of_another_day(self):
        # Day 100 of the moon holds the series of day 101, with its own body and day: sound, at its index
        header, records = self.files["solar_ephemeris"]
        place = MOON * header.num_days + 100
        records = list(records)
        records[place] = dataclasses.replace(records[place], coefficient=records[place + 1].coefficient)

        problems = self.joins(self.with_records("solar_ephemeris", records))
        self.assertEqual(len(problems), 1)
        self.assertIn("Moon: day 10", problems[0])

    def star_moved(self, star, year):
        header, records = self.files["star_positions"]
        place = star * header.num_years + year
        records = list(records)
        later = records[place + 1]
        records[place] = dataclasses.replace(records[place], x=later.x, y=later.y, z=later.z)
        return self.joins(self.with_records("star_positions", records))

    def test_year_of_another_year(self):
        problems = self.star_moved(FAST_STAR, 50)
        self.assertEqual(len(problems), 1)
        self.assertIn(f"Star {FAST_STAR}", problems[0])

    def test_slow_star_hides_what_does_no_harm(self):
        # A star that moves 0.01" a year cannot be told from its next year, and nothing is lost by it
        self.assertEqual(self.star_moved(SLOW_STAR, 50), [])

    def test_day_beyond_its_bound(self):
        # Body 3, day num_days + 2 has the index of body 4, day 2: only the bound tells them apart
        header, records = self.files["solar_ephemeris"]
        layout = LAYOUTS["solar_ephemeris"]
        place = MOON * header.num_days + 2
        stray = dataclasses.replace(records[place], body_index=MOON - 1, day_offset=header.num_days + 2)

        self.assertEqual(layout.index(stray, header), place)
        self.assertEqual(layout.out_of_bounds(stray, header), "day_offset")
        self.assertEqual(layout.out_of_bounds(records[place], header), "")


if __name__ == "__main__":
    unittest.main()
