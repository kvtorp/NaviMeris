"""
cardfiles.clean: what a run makes is removed, whatever the set's counts, and nothing else. python -m unittest discover
tests
"""

import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "NaviFication"))

import generate_formats  # noqa: E402

generate_formats.main()

from generated.formats import DATA_LAYOUTS  # noqa: E402
import cardfiles  # noqa: E402


def touch(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)

    with open(path, "wb") as f:
        f.write(b"x")


class Clean(unittest.TestCase):

    def test_clean(self):
        with tempfile.TemporaryDirectory() as folder:
            names = [layout.file for layout in DATA_LAYOUTS.values()]

            # Three copies and two header copies of an earlier run, a part file, and things not made by a run
            for copy in ("1", "2", "3"):
                for name in names:
                    touch(os.path.join(folder, copy, name))

            for copy in ("1", "2"):
                for name in names:
                    touch(os.path.join(folder, "headers", copy, name))

            touch(os.path.join(folder, "2", names[0] + ".part"))
            touch(os.path.join(folder, "1", "notes.txt"))
            touch(os.path.join(folder, "other", names[0]))
            touch(os.path.join(folder, names[0]))

            removed = cardfiles.clean(folder, DATA_LAYOUTS)

            self.assertEqual(removed, 5 * len(names) + 1)
            self.assertEqual(sorted(os.listdir(folder)), sorted(["1", "other", names[0]]))
            self.assertEqual(os.listdir(os.path.join(folder, "1")), ["notes.txt"])
            self.assertTrue(os.path.isfile(os.path.join(folder, "other", names[0])))

    def test_clean_no_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(cardfiles.clean(os.path.join(folder, "none"), DATA_LAYOUTS), 0)


if __name__ == "__main__":
    unittest.main()
