"""
The name index of a collection (NaviFication formats/background_index.toml): the device's autocomplete index (NaviPuter
lib/2_index, info/autocomplete-tree.md), made here, as it is large. Built as the device builds the index of its own
waypoints (WaypointIndexFile::addAll), but for the number: the waypoints in slot order, each by its name and its
Admiralty number, each leading to its slot. A name is indexed by its own words (collections_osm.own_name), as the word lists of NaviFication say:
the device does not have them, so a rebuild there, the last resort, would index the names as they are shown.

A vertex is the place between two characters of a name, led to by one of 39 characters: a to z without case, 0 to 9,
- / and . (Index::getIndexEdge). The compact layout (2026-12-24): each vertex names its first child and its next
sibling, the siblings in the order of their characters; 0 for none, as the root, vertex 0, is nobody's child or
sibling. The vertices are numbered as they are made, as the device makes them. A name already in the index keeps the
value it has, and is not counted again (Index::wrapAdd).
"""

from generated.formats import INDEX_EDGES as EDGES, LAYOUTS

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
        self.edges = [0]
        self.values = [None]
        self.children = [{}]
        self.matches = 0

    def add(self, text, value):
        edges = edges_of(text)

        # A name the index cannot hold would make the root a result: the device never adds one
        if not edges:
            return

        vertex = 0

        for edge in edges:
            if edge not in self.children[vertex]:
                self.children[vertex][edge] = len(self.parents)
                self.parents.append(vertex)
                self.edges.append(edge)
                self.values.append(None)
                self.children.append({})

            vertex = self.children[vertex][edge]

        if self.values[vertex] is None:
            self.values[vertex] = value
            self.matches += 1

    def lookup(self, text):
        """The value of a whole name, None if it is not in the index: for the checks."""
        vertex = 0

        for edge in edges_of(text):
            vertex = self.children[vertex].get(edge, 0)

            if vertex == 0:
                return None

        return self.values[vertex]

    def links(self):
        """Each vertex's first child and next sibling, the siblings in the order of their characters."""
        first = [0] * len(self.parents)
        following = [0] * len(self.parents)

        for vertex, children in enumerate(self.children):
            ordered = [children[e] for e in sorted(children)]
            first[vertex] = ordered[0] if ordered else 0

            for this, after in zip(ordered, ordered[1:]):
                following[this] = after

        return first, following


def tree_of(records, keys):
    """
    The tree of a collection's waypoints: each by its keys, the own words of the name shown and of its other names
    (collections_osm.unique_names: "Cabo de Formentor" as formentorcabo), and its Admiralty number; not by its number,
    which changes whenever the collection is made again
    """
    tree = Tree()

    for record, held in zip(records, keys):
        if record.deleted:
            continue

        for key in held if not record.route_only else []:
            tree.add(key, record.slot)

    return tree


def index(records, keys):
    """The header and the records of the collection's index file, the waypoints each by its key."""
    tree = tree_of(records, keys)
    first, following = tree.links()
    header = LAYOUT.new_header(vertex_count=len(tree.parents), match_count=tree.matches)
    vertices = [LAYOUT.record(vertex=n, parent=tree.parents[n], edge=tree.edges[n],
                              flags=0 if tree.values[n] is None else 1, value=tree.values[n] or 0, first=first[n],
                              next=following[n])
                for n in range(len(tree.parents))]
    return header, vertices
