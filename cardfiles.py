"""
Writing a card file: its header, then its records, packed by the writers generated from the NaviFication definitions.

The records must come in the order of their index, the place each one has in the file. A record out of place is an
error in the pipeline, and nothing is written: the file is made under a temporary name and renamed only when complete.

A data set has its copies (generation.toml), each in a numbered folder. Every record is packed once and written to
every copy in the same pass. The copies are of the same set, so a record has the same place in each: nothing to
rebase. A set may also have header copies, headers/1, headers/2 ...: each card file's header alone, the span it
holds, for a copy whose header is damaged.

NaviMeris is not a high-availability service: a run that fails, or leaves files that do not check out, is cleaned
away (clean), and every run starts clean, so that no file of an earlier run is left to be taken for this one's.
"""

import os
from contextlib import ExitStack
from dataclasses import fields

from generated.formats import FormatError


def copy_folders(folder, copies):
    """The numbered folders of a data set's copies, 1 to copies."""
    return [os.path.join(folder, str(number)) for number in range(1, copies + 1)]


def header_folders(folder, count):
    """The numbered folders of a data set's header copies, headers/1 to headers/count."""
    return [os.path.join(folder, "headers", str(number)) for number in range(1, count + 1)]


def numbered(folder):
    """The numbered folders in folder, as made for copies or header copies: 1, 2 ... whatever their count now."""
    if not os.path.isdir(folder):
        return []

    return [os.path.join(folder, name) for name in sorted(os.listdir(folder)) if name.isdigit()]


def clean(folder, layouts):
    """
    Removes what a run makes in a set's folder: the card files and their .part files in every numbered copy folder and
    header folder, whatever the set's counts now, then those folders if left empty. Nothing else is touched, since the
    folder may be given on the command line. Returns how many files were removed.
    """
    names = {layout.file for layout in layouts.values()}
    names |= {name + ".part" for name in names}
    headers = os.path.join(folder, "headers")
    removed = 0

    for numbered_folder in numbered(folder) + numbered(headers):
        for name in os.listdir(numbered_folder):
            if name in names:
                os.remove(os.path.join(numbered_folder, name))
                removed += 1

        if not os.listdir(numbered_folder):
            os.rmdir(numbered_folder)

    if os.path.isdir(headers) and not os.listdir(headers):
        os.rmdir(headers)

    return removed


def values(item, leave_out=()):
    """The fields of a header or record, as the keyword arguments of its writer."""
    return {f.name: getattr(item, f.name) for f in fields(item) if f.name not in leave_out}


def write(folders, layout, header, records):
    """Writes one card file into each folder. Returns the paths and the number of records."""
    paths = [os.path.join(folder, layout.file) for folder in folders]
    partials = [path + ".part" for path in paths]
    count = 0

    try:
        with ExitStack() as stack:
            outs = [stack.enter_context(open(partial, "wb")) for partial in partials]
            write_all(outs, layout.pack_header(**values(header, leave_out=("file_type",))))

            for position, record in enumerate(records):
                if layout.index(record, header) != position:
                    raise FormatError(f"{layout.file}: record {position} belongs at {layout.index(record, header)}")

                beyond = layout.out_of_bounds(record, header)

                if beyond:
                    raise FormatError(f"{layout.file}: record {position} has its {beyond} beyond its bound")

                write_all(outs, layout.pack_record(**values(record)))
                count = position + 1

        for partial, path in zip(partials, paths):
            os.replace(partial, path)
    finally:
        for partial in partials:
            if os.path.exists(partial):
                os.remove(partial)

    return paths, count


def write_header(folders, layout, header):
    """Writes the header alone of a card file into each folder, under the card file's name. Returns the paths."""
    data = layout.pack_header(**values(header, leave_out=("file_type",)))
    paths = [os.path.join(folder, layout.file) for folder in folders]

    for path in paths:
        with open(path + ".part", "wb") as out:
            out.write(data)

        os.replace(path + ".part", path)

    return paths


def write_all(outs, data):
    for out in outs:
        out.write(data)
