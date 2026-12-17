"""
The name index of a collection (NaviFication formats/background_index.toml): the device's autocomplete index (NaviPuter
lib/2_index, info/autocomplete-tree.md), made here, as it is large. Built as the device builds the index of its own
waypoints (WaypointIndexFile::addAll): the waypoints in slot order, each by its name, then by WP<number>, each leading
to its slot. A name is indexed by its own words (collections_osm.own_name), as the word lists of NaviFication say:
the device does not have them, so a rebuild there, the last resort, would index the names as they are shown.

A vertex is the place between two characters of a name. Its edges lead on by the next character, 39 of them: a to z
without case, 0 to 9, - / and . (Index::getIndexEdge); 0 for none, as the root, vertex 0, is never led to. A name
already in the index keeps the value it has, and is not counted again (Index::wrapAdd).
"""

from generated.formats import BACKGROUND_INDEX_EDGES as EDGES, LAYOUTS

LAYOUT = LAYOUTS["background_index"]
NAME_LENGTH = 16


def edges_of(text):
    """The characters of a name the index holds, as their edges, of the first 16 characters (Index::sanitise)."""
    edges = []

    for c in text[:NAME_LENGTH]:
        if "a" <= c <= "z":
            edges.append(ord(c) - ord("a"))
        elif "A" <= c <= "Z":
            edges.append(ord(c) - ord("A"))
        elif "0" <= c <= "9":
            edges.append(ord(c) - ord("0") + 26)
        elif c in "-/.":
            edges.append(36 + "-/.".index(c))

    return edges


class Tree:
    def __init__(self):
        self.parents = [0]
        self.values = [None]
        self.next = [[0] * EDGES]
        self.matches = 0

    def add(self, text, value):
        edges = edges_of(text)

        # A name the index cannot hold would make the root a result: the device never adds one
        if not edges:
            return

        vertex = 0

        for edge in edges:
            if self.next[vertex][edge] == 0:
                self.next[vertex][edge] = len(self.parents)
                self.parents.append(vertex)
                self.values.append(None)
                self.next.append([0] * EDGES)

            vertex = self.next[vertex][edge]

        if self.values[vertex] is None:
            self.values[vertex] = value
            self.matches += 1

    def lookup(self, text):
        """The value of a whole name, None if it is not in the index: for the checks."""
        vertex = 0

        for edge in edges_of(text):
            vertex = self.next[vertex][edge]

            if vertex == 0:
                return None

        return self.values[vertex]


def tree_of(records, keys):
    """
    The tree of a collection's waypoints, as the device adds them: each by its keys, the own words of the name shown and
    of its other names (collections_osm.unique_names: "Cabo de Formentor" as formentorcabo), and by its number
    """
    tree = Tree()

    for record, held in zip(records, keys):
        if record.deleted:
            continue

        for key in held if not record.route_only else []:
            tree.add(key, record.slot)

        tree.add(f"WP{record.number}", record.slot)

    return tree


def index(records, keys):
    """The header and the records of the collection's index file, the waypoints each by its key."""
    tree = tree_of(records, keys)
    header = LAYOUT.new_header(vertex_count=len(tree.parents), match_count=tree.matches)
    vertices = [LAYOUT.record(vertex=n, parent=tree.parents[n], flags=0 if tree.values[n] is None else 1,
                              value=tree.values[n] or 0, next=tuple(tree.next[n]))
                for n in range(len(tree.parents))]
    return header, vertices
