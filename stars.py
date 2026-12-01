import csv
import struct

from skyfield.api import load
from skyfield.data import hipparcos
from skyfield.positionlib import SSB
from skyfield.starlib import Star

from checksum import UbxChecksum
from constants import *

# Alpha Centauri A with its orbit around the A-B barycentre lives with the device, in NaviPuter's tools, so that the
# star file and the self test's references are made from the same model
import os
import sys
sys.path.insert(0, os.environ.get("NAVIPUTER_TOOLS", r"C:\Users\kvtor\CLionProjects\NaviPuter\tools"))
from alpha_centauri import rigil_kentaurus


def pack_star(index: int, name: str) -> bytes:
    if not (0 <= index <= 127):
        raise ValueError(f"index {index} too big for signed byte")
    if not name.isascii():
        raise ValueError(f"name {name!r} must be ASCII")
    if len(name) > 15:
        raise ValueError(f"name {name!r} exceeds 15 characters")

    return struct.pack("<B16s", index, name.encode('ascii'))

# 1. Load Hipparcos Catalog via Skyfield's built-in helper
with load.open(hipparcos.URL) as f:
    df = hipparcos.load_dataframe(f)

csvfile = open( 'hip_numbers.txt', newline = '' )
star_reader = csv.reader(csvfile, delimiter =',')
# 3. Create your timescale object
ts = load.timescale()

catalog = open(STAR_CATALOG_FILE, "wb")
f_out = open(STAR_FILE, "wb")

num_stars = 0

for row in enumerate(star_reader):
    num_stars = num_stars + 1

csvfile = open( 'hip_numbers.txt', newline = '' )
star_reader = csv.reader(csvfile, delimiter =',')

# header for star catalog:
# type 2, unsigned byte
# number of stars, unsigned byte
# header checksum

header_checksum = UbxChecksum()
catalog.write(header_checksum.update( struct.pack("<BB", 2, num_stars) ))
catalog.write(header_checksum.digest())

# header for star positions:
# type 3, unsigned byte
# number of stars, unsigned byte
# Start year, unsigned int
# Number of years/positions, unsigned byte
# header checksum
header_checksum = UbxChecksum()
f_out.write(header_checksum.update(struct.pack("<BBIB", 3, num_stars, 2000, 100)))
f_out.write(header_checksum.digest())


for starIndex, row in enumerate(star_reader):
    star_name_checksum = UbxChecksum()
    catalog.write(star_name_checksum.update( pack_star(starIndex, row[0]) ) )
    catalog.write(star_name_checksum.digest())

    # 2. Select a Navigation Star (e.g., Arcturus - HIP 69673)
    star_row = df.loc[int(row[1])]
    observedStar = Star.from_dataframe(star_row)

    for year in range(2000, 2100, 1):
        # 4. Define the target epoch year, in a normal calendar this is noon Jan 1, noon gives an integer number of JDs
        t_epoch = ts.utc(year, 1, 1, 12, 0, 0)
        # Hipparcos gives alpha Centauri A a straight line; it orbits the A-B barycentre, arcseconds off that by now
        if row[0] == "Rigil Kentaurus":
            observedStar = rigil_kentaurus(Star, ts, t_epoch.J)
        # 5. Observe the star from the Solar System Barycenter (Object ID 0)
        barycentric_star = SSB.at(t_epoch).observe(observedStar)

        # 6. Extract the raw J2000 SSB vector
        raw_vector = barycentric_star.xyz.au
        length = (raw_vector[0]**2 + raw_vector[1]**2 + raw_vector[2]**2)**0.5

        normalised_x = raw_vector[0] / length
        normalised_y = raw_vector[1] / length
        normalised_z = raw_vector[2] / length

        position_checksum = UbxChecksum()

        f_out.write(
            position_checksum.update(
                struct.pack(
                    "<BBffff", int(starIndex), year-2000,
                    float(normalised_x), float(normalised_y), float(normalised_z), float(barycentric_star.distance().km)) ) )
        f_out.write(position_checksum.digest())

f_out.close()
catalog.close()

# Do the planets

catalog = open(SOLAR_CATALOG_FILENAME, "wb")
header_checksum = UbxChecksum()
catalog.write(header_checksum.update( struct.pack("<BB", 4, 8) ))
catalog.write(header_checksum.digest())

body_name_checksum = UbxChecksum()
catalog.write(body_name_checksum.update(struct.pack("<BB16s", PACK_SUN, 1, "Sun".encode('ascii'))))
catalog.write(body_name_checksum.digest())

body_name_checksum = UbxChecksum()
catalog.write(body_name_checksum.update(struct.pack("<BB16s", PACK_VENUS, 1, "Venus".encode('ascii'))))
catalog.write(body_name_checksum.digest())

body_name_checksum = UbxChecksum()
catalog.write(body_name_checksum.update(struct.pack("<BB16s", PACK_BEAM, 0, "BEAM".encode('ascii'))))
catalog.write(body_name_checksum.digest())

body_name_checksum = UbxChecksum()
catalog.write(body_name_checksum.update(struct.pack("<BB16s", PACK_EARTH, 0, "Earth".encode('ascii'))))
catalog.write(body_name_checksum.digest())

body_name_checksum = UbxChecksum()
catalog.write(body_name_checksum.update(struct.pack("<BB16s", PACK_MOON, 1, "Moon".encode('ascii'))))
catalog.write(body_name_checksum.digest())

body_name_checksum = UbxChecksum()
catalog.write(body_name_checksum.update(struct.pack("<BB16s", PACK_MARS, 1, "Mars".encode('ascii'))))
catalog.write(body_name_checksum.digest())

body_name_checksum = UbxChecksum()
catalog.write(body_name_checksum.update(struct.pack("<BB16s", PACK_JUPITER, 1, "Jupiter".encode('ascii'))))
catalog.write(body_name_checksum.digest())

body_name_checksum = UbxChecksum()
catalog.write(body_name_checksum.update(struct.pack("<BB16s", PACK_SATURN, 1, "Saturn".encode('ascii'))))
catalog.write(body_name_checksum.digest())

catalog.close()
