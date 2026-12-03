"""
The navigation stars: their catalogue, and their positions seen from the solar system barycentre.

The positions hold one record per star and year, at noon UTC on 1 January, the stars in their order, each star's
years in order: the index rule of formats/star_positions.toml. A record is the unit vector to the star, light time
and aberration as seen from the barycentre included, and its distance. The stars are decisions/stars.toml, found in
Hipparcos by their hip number; the years are the data set's.
"""

from skyfield.api import load
from skyfield.data import hipparcos
from skyfield.positionlib import SSB
from skyfield.starlib import Star

from generated.formats import LAYOUTS
from navification.models import alpha_centauri

CATALOGUE = LAYOUTS["star_catalogue"]
POSITIONS = LAYOUTS["star_positions"]


def catalogue(stars):
    header = CATALOGUE.new_header(num_stars=len(stars))
    records = (CATALOGUE.record(star_index=star.index, star_name=star.name) for star in stars)
    return header, records


def positions(stars, hipparcos_path, first_year, years):
    """The header and the records of the star positions. The records are made as they are written."""
    with open(hipparcos_path, "rb") as f:
        table = hipparcos.load_dataframe(f)

    timescale = load.timescale()
    models = {star.index: model(star, table, timescale) for star in stars}
    header = POSITIONS.new_header(num_stars=len(stars), start_year=first_year, num_years=years)
    records = (position(star, year_index, models[star.index], timescale.utc(first_year + year_index, 1, 1, 12, 0, 0))
               for star in stars for year_index in range(years))
    return header, records


def model(star, table, timescale):
    """How the star moves: a function from a time to a Skyfield Star, by the star's model in stars.toml."""
    if star.model == "":
        catalogue_star = Star.from_dataframe(table.loc[star.hip])
        return lambda epoch: catalogue_star

    if star.model == "alpha_centauri":
        # Hipparcos gives alpha Centauri A a straight line; it orbits the A-B barycentre, arcseconds off that by now
        return lambda epoch: alpha_centauri.rigil_kentaurus(Star, timescale, epoch.J)

    raise ValueError(f"{star.name}: no model {star.model!r}")


def position(star, year_index, star_at, epoch):
    seen = SSB.at(epoch).observe(star_at(epoch))
    x, y, z = seen.xyz.au
    length = (x ** 2 + y ** 2 + z ** 2) ** 0.5
    return POSITIONS.record(star_index=star.index, year_index=year_index, x=x / length, y=y / length, z=z / length,
                            distance=seen.distance().km)
