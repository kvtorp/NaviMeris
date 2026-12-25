"""
The magnetic model's check, on the file as made and on faults planted in it: two coefficients swapped, an h of order
0, a coefficient off by a little. Needs the model's archive in the source cache (python -m navification.fetch), 43 KB.
python -m unittest discover tests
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

from navification.load import load  # noqa: E402
import magnetic  # noqa: E402

DEFINITIONS = load(os.path.join(HERE, "NaviFication"))


class MagneticModel(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.header, cls.records = magnetic.model_file(DEFINITIONS.magnetic, DEFINITIONS)

    def check(self, records, header=None):
        return magnetic.check(DEFINITIONS.magnetic, DEFINITIONS, header or self.header, records)

    def test_as_made(self):
        self.assertEqual((self.header.model, self.header.degree, len(self.records)), ("WMM-2025", 12, 90))
        self.assertEqual((self.header.epoch, self.header.valid_until), (2025.0, 2030.0))
        self.assertEqual(self.check(self.records), [])

    def test_swapped_records(self):
        records = list(self.records)
        records[3], records[4] = records[4], records[3]
        self.assertIn("not n = 1 to 12", self.check(records)[0])

    def test_h_of_order_zero(self):
        records = list(self.records)
        records[0] = dataclasses.replace(records[0], h=1.0)
        self.assertTrue(any("order 0" in p for p in self.check(records)))

    def test_coefficient_off(self):
        # g(1,0) off by 0.1 nT, the coefficient file's last digit: NOAA's test values see it
        records = list(self.records)
        records[0] = dataclasses.replace(records[0], g=records[0].g + 0.1)
        self.assertTrue(any("off NOAA's test values" in p for p in self.check(records)))


if __name__ == "__main__":
    unittest.main()
