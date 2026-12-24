"""
The location index of a collection, and the lists it leads to (NaviFication formats/background_location_index.toml,
background_location_lists.toml; the user, 2026-12-18, NaviPuter info/lights.md, "The location index"): the places
near a position, found by its location hash, for the device's Nearby.

The index is the autocomplete index's tree (collection_index.Tree), keyed by the hash: a vertex is a cell of as many
characters as it is deep, its edges the next character. Each vertex but the root holds a list: the places whose
quadrant touches its cell (navification.location_hash.quadrant_cells), so every place within half a side of the cell.
A cell is split into the next character only while its list is longer than split_above, the rows of Nearby: the tree
goes no deeper than a screenful, and a position's hash, followed down it as far as it goes, stops at the first cell
whose places fit on the screen. A deeper cell's list is a part of its parent's, so nothing is lost by stopping.

A collection is listed from the widest zoom its use needs, its listed_from (the user, 2026-12-23; NaviFication
decisions/collections.toml): a cell shorter than that is a vertex on the way, with no list, flags 0, and always split,
so that the tree reaches listed_from wherever a place is.

The lists are runs of consecutive records in the lists file, one run a vertex, in the order of the vertices, within a
run in slot order, the last record of each flagged. A vertex's value is its run's first record; bit 0 of its flags
says it has one, bits 1 to 7 its length, run_most for that many or more.
"""

from collection_index import edges_of
from generated.formats import BACKGROUND_LOCATION_INDEX_EDGES as EDGES
from generated.formats import BACKGROUND_LOCATION_LISTS_RUN_MOST as RUN_MOST
from generated.formats import BACKGROUND_LOCATION_LISTS_SPLIT_ABOVE as SPLIT_ABOVE
from generated.formats import LAYOUTS
from navification.location_hash import LENGTH, quadrant_cells

INDEX_LAYOUT = LAYOUTS["background_location_index"]
LISTS_LAYOUT = LAYOUTS["background_location_lists"]
LAST_OF_RUN = 1


def cell_lists(records, listed_from=1):
    """
    Each cell of the tree, and its places' slots, in slot order: cells of one character first, then those of two under
    the cells split, and so on, a length in the order its cells were first met. A cell shorter than listed_from has
    None for its list, and is split
    """
    places = [r for r in records if not r.deleted and not r.route_only]
    lists = {}
    split = None

    for length in range(1, LENGTH + 1):
        here = {}

        for record in places:
            for cell in quadrant_cells(*record.location, length):
                if split is None or cell[:-1] in split:
                    here.setdefault(cell, []).append(record.slot)

        lists.update({cell: None for cell in here} if length < listed_from else here)
        split = {cell for cell, slots in here.items() if length < listed_from or len(slots) > SPLIT_ABOVE}

        if not split:
            break

    return lists


def index(records, listed_from=1):
    """
    The location index's header and vertices, and the lists' header and records, of a collection's waypoints: a
    vertex a cell, in the order cell_lists gives them, the root first; a cell shorter than listed_from without a list
    """
    lists = cell_lists(records, listed_from)
    vertex_of = {"": 0}
    parents = [0]
    next_vertices = [[0] * EDGES]
    runs = [None]

    for cell, slots in lists.items():
        parent = vertex_of[cell[:-1]]
        edge = edges_of(cell[-1])[0]
        vertex_of[cell] = len(parents)
        next_vertices[parent][edge] = len(parents)
        parents.append(parent)
        next_vertices.append([0] * EDGES)
        runs.append(slots)

    vertices = []
    entries = []

    for vertex, slots in enumerate(runs):
        if slots is None:
            vertices.append(INDEX_LAYOUT.record(vertex=vertex, parent=parents[vertex], flags=0, value=0,
                                                next=tuple(next_vertices[vertex])))
            continue

        flags = 1 | (min(len(slots), RUN_MOST) << 1)
        vertices.append(INDEX_LAYOUT.record(vertex=vertex, parent=parents[vertex], flags=flags, value=len(entries),
                                            next=tuple(next_vertices[vertex])))

        for n, slot in enumerate(slots):
            entries.append(LISTS_LAYOUT.record(entry=len(entries), value=slot,
                                               flags=LAST_OF_RUN if n == len(slots) - 1 else 0))

    run_count = sum(1 for slots in runs if slots is not None)
    index_header = INDEX_LAYOUT.new_header(vertex_count=len(vertices), match_count=run_count)
    lists_header = LISTS_LAYOUT.new_header(entry_count=len(entries), run_count=run_count)
    return (index_header, vertices), (lists_header, entries)


def walk(vertices, entries, location_hash, length=None):
    """
    The device's way, for the checks: the hash followed down the tree as far as it goes, or to length, and the slots of
    the run of the vertex where it stops; [] where it leads to nothing, or to a cell without a list
    """
    vertex = 0

    for edge in edges_of(location_hash[:length]):
        following = vertices[vertex].next[edge]

        if following == 0:
            break

        vertex = following

    if vertex == 0 or not vertices[vertex].flags & 1:
        return []

    slots = []
    entry = vertices[vertex].value

    while True:
        slots.append(entries[entry].value)

        if entries[entry].flags & LAST_OF_RUN:
            return slots

        entry += 1
