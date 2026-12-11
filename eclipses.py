"""
The eclipses of Jupiter's four large moons: each moment one goes out in the planet's shadow, or comes back, as seen
from the Earth. The moment is the same for every observer, so it is a clock in the sky.

The calendar holds one record per event, in the order they are seen, over the data set's span of days (planets.span).
How an eclipse is found, the moons and the shapes are decisions/eclipses.toml. For each moon:

1. Skyfield's find_discrete looks every LOOK days whether the moon is dark, with less than the decided part of its
   light left, and wherever that changes, closes in on the moment. An eclipse shorter than a look can be missed; only
   Callisto grazing the shadow makes one, fading too slowly to tell the time by.
2. Those that can be seen are kept: when the light reaches the Earth, the moon is far enough out from the planet's
   edge (which leaves out those behind it), and the planet from the Sun.
3. Each is given its maps of the moons, before and after.

The light of a moon is the part of the Sun its face sees past the planet, averaged over points spread evenly on it.
The planet is flattened, so everything is stretched along its axis until it is a sphere, straight lines staying
straight. Light takes its time: the shadow at the moon is of the planet as it was when the light passed it, and of the
Sun as it was when the light left. The limb of the Sun darkened, and Jupiter's air bending the light, are left out:
seconds each.
"""

from collections import namedtuple

import numpy as np
from skyfield.api import load
from skyfield.searchlib import find_discrete

from generated.formats import JUPITER_ECLIPSES_REAPPEARS_BIT, LAYOUTS
from planets import TT_MINUS_UTC_DAYS, segment, span

CALENDAR = LAYOUTS["jupiter_eclipses"]

LIGHT_KM_PER_DAY = 299792.458 * 86400

STRETCH = 366                           # days searched at a time, so that a century takes no more memory than a year
LOOK = 10 / 1440                        # days between looks; Io is two hours in the shadow

# The points on a moon's face: rings of equal area, so that every point is worth the same
RINGS = 16
SPOKES = 32

# What planets.segment needs to know of a body
Segment = namedtuple("Segment", "name target center")

Event = namedtuple("Event", "julian_date moon reappears before after")

# The places of a map on either side of the planet
SIDE = 4


class Jupiter:
    """The positions of everything, km from the solar system barycentre at days TDB, and the light of the moons."""

    def __init__(self, decisions, kernel, moons_kernel, first_day, end_day):
        def find(which, name, target, center):
            return segment(which, Segment(name, target, center), first_day, end_day)

        self.decisions = decisions
        self.system = find(kernel, "Jupiter's system", decisions.barycentre, 0)
        self.solar = find(kernel, "Sun", 10, 0)
        self.earth_moon = find(kernel, "Earth-Moon", 3, 0)
        self.earth_from = find(kernel, "Earth", 399, 3)
        self.planet_from = find(moons_kernel, "Jupiter", decisions.planet, decisions.barycentre)
        self.moon_from = {m.number: find(moons_kernel, m.name, m.target, decisions.barycentre)
                          for m in decisions.moons}

        self.radius = {m.number: m.radius for m in decisions.moons}
        ra, dec = np.radians((decisions.pole_ra, decisions.pole_dec))
        self.pole = np.array((np.cos(dec) * np.cos(ra), np.cos(dec) * np.sin(ra), np.sin(dec)))

    def planet(self, t):
        return (self.system.compute(t) + self.planet_from.compute(t)).T

    def moon(self, number, t):
        return (self.system.compute(t) + self.moon_from[number].compute(t)).T

    def sun(self, t):
        return self.solar.compute(t).T

    def earth(self, t):
        return (self.earth_moon.compute(t) + self.earth_from.compute(t)).T

    def stretched(self, vectors):
        """Along the planet's axis, as far as makes the planet a sphere of its equatorial radius."""
        factor = self.decisions.equatorial_radius / self.decisions.polar_radius - 1
        return vectors + factor * (vectors @ self.pole)[..., None] * self.pole

    def shadow(self, number, t):
        """
        The moon from the planet, and the direction of the sunlight that reaches it, at days t. The light passed the
        planet, and left the Sun, that much before.
        """
        moon = self.moon(number, t)
        sun_distance = length(moon - self.sun(t))
        behind = moon - self.planet(t)
        light = unit(moon - self.sun(t - sun_distance / LIGHT_KM_PER_DAY))
        passed = t - np.sum(behind * light, axis=-1) / LIGHT_KM_PER_DAY
        return moon - self.planet(passed), light, sun_distance

    def dark(self, number, t):
        """Whether less than the decided part of the moon's light is left, at each of the days t."""
        radius = self.radius[number]
        moon, light, _ = self.shadow(number, t)
        off, behind = across(self.stretched(moon), unit(self.stretched(light)))
        # Only a moon at the shadow's edge takes a look at its whole face: its edge, and the blur, narrower than that
        edge = np.abs(off - self.decisions.equatorial_radius) < 2 * radius
        dark = (behind > 0) & (off < self.decisions.equatorial_radius)
        at_edge = edge & (behind > 0)

        if at_edge.any():
            dark[at_edge] = self.light(number, t[at_edge]) < self.decisions.light

        return dark

    def light(self, number, t):
        """The part of the moon's light that is left, 0 to 1, at each of the days t."""
        radius = self.radius[number]
        moon, light, sun_distance = self.shadow(number, t)
        side = unit(np.cross(light, self.pole))
        up = np.cross(side, light)
        x, y = face()
        points = moon[:, None, :] + radius * (x[:, None] * side[:, None, :] + y[:, None] * up[:, None, :])

        off, behind = across(self.stretched(points), unit(self.stretched(light))[:, None, :])
        # The Sun's radius as a distance across the shadow's edge, at the moon
        blur = behind * (self.decisions.sun_radius / sun_distance)[:, None]
        return np.mean(sun_seen((off - self.decisions.equatorial_radius) / blur), axis=1)

    def left(self, number, utc):
        """When the light seen on Earth at days UTC left the moon: days TDB."""
        arrives = utc + TT_MINUS_UTC_DAYS
        t = arrives

        for _ in range(4):
            t = arrives - length(self.moon(number, t) - self.earth(arrives)) / LIGHT_KM_PER_DAY

        return t

    def seen(self, number, t):
        """
        When the moon's light that left at days t reaches the Earth, days TDB, and whether the moon is then far enough
        from the planet and the Sun to be seen.
        """
        moon = self.moon(number, t)
        arrives = t

        for _ in range(4):
            arrives = t + length(moon - self.earth(arrives)) / LIGHT_KM_PER_DAY

        earth = self.earth(arrives)
        line = unit(moon - earth)
        off, _ = across(self.stretched(moon - self.planet(t)), unit(self.stretched(line)))
        from_limb = (off - self.decisions.equatorial_radius) / length(moon - earth)
        from_sun = np.arccos(np.clip(np.sum(line * unit(self.sun(arrives) - earth), axis=-1), -1, 1))
        return arrives, ((np.degrees(from_limb) * 3600 >= self.decisions.limb_least)
                         & (np.degrees(from_sun) >= self.decisions.sun_least))


    def beside(self, number, t):
        """
        Where a moon appears beside the planet, at days t: the planet's radii east of it, negative to the west, and
        whether it can be seen, neither dark nor in front of the planet or behind it.
        """
        moon = self.moon(number, t) - self.planet(t)
        line = unit(self.planet(t) - self.earth(t + length(self.planet(t) - self.earth(t)) / LIGHT_KM_PER_DAY))
        east = unit(np.cross(self.pole, line))
        off, _ = across(self.stretched(moon), unit(self.stretched(line)))
        radius = self.decisions.equatorial_radius
        return np.sum(moon * east, axis=-1) / radius, (off >= radius) & ~self.dark(number, t)

    def maps(self, number, t, reappears):
        """The maps before and after each event of a moon, at days t; reappears is of each, whether it comes back."""
        beside = {m.number: self.beside(m.number, t) for m in self.decisions.moons}
        pairs = []

        for n, back in enumerate(reappears):
            # The moon itself is in one of the two, whatever this very moment says
            moons = {m: float(east[n]) for m, (east, seen) in beside.items() if seen[n] or m == number}
            places = map_places(moons, self.decisions.map_edges)
            lit = sum(places.values())
            dark = lit - places[number]
            pairs.append((dark, lit) if back else (lit, dark))

        return pairs


def map_places(moons, edges):
    """
    The bit of each moon in a map, from how far east of the planet it is. On either side the moons stay in their order,
    each in the place of its distance, or the nearest to it when that is taken: four places hold four moons.
    """
    bits = {}

    for side in (1, -1):
        out = sorted((side * east, moon) for moon, east in moons.items() if (east >= 0) == (side == 1))
        places = []

        for distance, _ in out:
            own = sum(distance >= edge for edge in edges)
            places.append(max(own, places[-1] + 1 if places else 0))

        for n in range(len(places)):
            # Those pushed beyond the last place come back in, and push the ones before them
            places[n] = min(places[n], SIDE - len(places) + n)

        for place, (_, moon) in zip(places, out):
            bits[moon] = 1 << (SIDE + place if side == 1 else SIDE - 1 - place)

    return bits


def length(vectors):
    return np.linalg.norm(vectors, axis=-1)


def unit(vectors):
    return vectors / length(vectors)[..., None]


def across(vectors, direction):
    """The length of vectors at right angles to the direction, and their length along it."""
    along = np.sum(vectors * direction, axis=-1)
    return length(vectors - along[..., None] * direction), along


def face():
    """The points on a moon's face, in its radii: x, y."""
    r = np.sqrt((np.arange(RINGS) + 0.5) / RINGS)
    angle = 2 * np.pi * np.arange(SPOKES) / SPOKES
    return np.outer(r, np.cos(angle)).ravel(), np.outer(r, np.sin(angle)).ravel()


def sun_seen(x):
    """The part of the Sun's disc seen past a straight edge, its centre x solar radii clear of it."""
    x = np.clip(x, -1, 1)
    return 1 - (np.arccos(x) - x * np.sqrt(1 - x * x)) / np.pi


def find(jupiter, first, end):
    """Every event seen from the start of Julian day first to that of end, UTC, in order."""
    return [event for start in range(first, end, STRETCH)
            for event in find_stretch(jupiter, start, min(start + STRETCH, end))]


def find_stretch(jupiter, first, end):
    timescale = load.timescale(builtin=True)
    start, stop = timescale.tdb_jd(first - 1), timescale.tdb_jd(end + 1)
    events = []

    for moon in jupiter.decisions.moons:
        def dark(time):
            return jupiter.dark(moon.number, time.tdb)

        dark.step_days = LOOK
        changes, goes_out = find_discrete(start, stop, dark)
        arrives, seen = jupiter.seen(moon.number, changes.tdb)
        utc = arrives - TT_MINUS_UTC_DAYS
        kept = seen & (utc >= first) & (utc < end)
        back = [not out for out in goes_out[kept]]
        maps = jupiter.maps(moon.number, changes.tdb[kept], back)
        events += [Event(float(date), moon.number, reappears, *pair)
                   for date, reappears, pair in zip(utc[kept], back, maps)]

    return sorted(events)


def calendar(decisions, kernel, moons_kernel, data_set):
    """The header and the records of the calendar, over the data set's span."""
    first, days = span(data_set)
    # Room around the span, for the time light takes
    jupiter = Jupiter(decisions, kernel, moons_kernel, first - 2, first + days + 2)
    events = find(jupiter, first, first + days)
    header = CALENDAR.new_header(julian_start=first, num_days=days, num_events=len(events))
    records = (CALENDAR.record(order=order, julian_date=event.julian_date,
                               event=event.moon + (JUPITER_ECLIPSES_REAPPEARS_BIT if event.reappears else 0),
                               before=event.before, after=event.after)
               for order, event in enumerate(events))
    return header, records
