"""
The solar system: the catalogue of its bodies, and their ephemeris, as Chebyshev series fitted to the JPL kernel.

The ephemeris holds one record per body and day, the bodies in the order of their numbers, each body's days in order:
the index rule of formats/solar_ephemeris.toml. A day runs from noon to noon, UTC. The bodies, with the segment of
the kernel each one comes from, are decisions/bodies.toml; the span is the data set's.
"""

import datetime
from functools import reduce
from operator import add

import numpy as np
from jplephem.calendar import compute_julian_day

from generated.formats import LAYOUTS, SOLAR_EPHEMERIS_COEFFICIENTS

CATALOGUE = LAYOUTS["solar_catalogue"]
EPHEMERIS = LAYOUTS["solar_ephemeris"]

DEGREE = SOLAR_EPHEMERIS_COEFFICIENTS - 1

# The ephemeris is in UTC, by design: TT - UTC is taken as 69.184 s, 32.184 s and the 37 leap seconds since 2017
TT_MINUS_UTC_DAYS = 69.184 / (60 * 60 * 24)

# The Chebyshev-Gauss-Lobatto nodes, the points of a day where the kernel is sampled, from +1 down to -1
NODES = np.cos(np.pi * np.arange(DEGREE + 1) / DEGREE)


def span(data_set):
    """The Julian day number of the first day, and the number of days, of the data set's planets."""
    start = datetime.date.fromisoformat(data_set.planets_start)
    first = compute_julian_day(start.year, start.month, start.day)
    end = compute_julian_day(start.year + data_set.planets_years, start.month, start.day)
    return first, end - first


def catalogue(bodies):
    header = CATALOGUE.new_header(num_objects=len(bodies))
    records = (CATALOGUE.record(body_index=body.number, used=int(body.used), name=body.name) for body in bodies)
    return header, records


def ephemeris(bodies, kernel, first_day, days):
    """The header and the records of the ephemeris. The records are made as they are written."""
    segments = {body.number: segment(kernel, body, first_day, first_day + days) for body in bodies}
    header = EPHEMERIS.new_header(julian_start=first_day, num_days=days)
    records = (EPHEMERIS.record(body_index=body.number, day_offset=day,
                                coefficient=day_series(segments[body.number], first_day + day))
               for body in bodies for day in range(days))
    return header, records


def segment(kernel, body, first_day, end_day):
    """The segment of the kernel that gives the body's position over the whole span."""
    covering = [s for s in kernel.segments
                if s.center == body.center and s.target == body.target and s.start_jd <= first_day
                and end_day <= s.end_jd]

    if not covering:
        raise ValueError(f"{body.name}: no segment {body.center} -> {body.target} in the kernel covers Julian days "
                         f"{first_day} to {end_day}")

    return covering[0]


def day_series(day_segment, day):
    """The Chebyshev coefficients of x, y and z over the day that starts at noon of the Julian day number."""
    positions = day_segment.compute(day + TT_MINUS_UTC_DAYS + 0.5 * (NODES + 1.0))
    return tuple(chebyshev(positions[axis]) for axis in range(3))


def chebyshev(samples):
    """
    The coefficients c0 ... cN of the Chebyshev series through the samples at the nodes: a discrete cosine transform
    of type I, the end points weighted by a half. The terms are added in order, plainly, as the card files have been
    made so far: sum() would add floats with compensation, and change the last bits.
    """
    return tuple((2.0 / DEGREE) * end_weight(j)
                 * reduce(add, (end_weight(k) * samples[k] * np.cos(j * np.pi * k / DEGREE)
                                for k in range(DEGREE + 1)), 0.0)
                 for j in range(DEGREE + 1))


def end_weight(n):
    return 0.5 if n in (0, DEGREE) else 1.0
