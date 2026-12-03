"""
Writing a card file: its header, then its records, packed by the writers generated from the NaviFication definitions.

The records must come in the order of their index, the place each one has in the file. A record out of place is an
error in the pipeline, and nothing is written: the file is made under a temporary name and renamed only when complete.
"""

import os
from dataclasses import fields

from generated.formats import FormatError


def values(item, leave_out=()):
    """The fields of a header or record, as the keyword arguments of its writer."""
    return {f.name: getattr(item, f.name) for f in fields(item) if f.name not in leave_out}


def write(folder, layout, header, records):
    """Writes one card file into folder. Returns its path and the number of records."""
    path = os.path.join(folder, layout.file)
    partial = path + ".part"
    count = 0

    try:
        with open(partial, "wb") as out:
            out.write(layout.pack_header(**values(header, leave_out=("file_type",))))

            for position, record in enumerate(records):
                if layout.index(record, header) != position:
                    raise FormatError(f"{layout.file}: record {position} belongs at {layout.index(record, header)}")

                out.write(layout.pack_record(**values(record)))
                count = position + 1

        os.replace(partial, path)
    finally:
        if os.path.exists(partial):
            os.remove(partial)

    return path, count
