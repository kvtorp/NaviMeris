# JPL NAIF ID mapping: 1=Mercury, 2=Venus, 3=Earth/Moon Barycenter, 0=Sun, 301=Moon
# System Barycenters (Shared centers of mass)
BARY_SOLAR_SYSTEM = 0
BARY_MERCURY = 1
BARY_VENUS = 2
BARY_EARTH_MOON = 3
BARY_MARS = 4
BARY_JUPITER = 5
BARY_SATURN = 6

# Major Navigational Physical Bodies & Moons
BODY_SUN = 10
BODY_EARTH = 399  # Physical Earth center
BODY_VENUS = 299  # Physical Venus center
BODY_MARS = 499  # Physical Mars center
BODY_JUPITER = 599  # Physical Jupiter center
BODY_SATURN = 699  # Physical Saturn center
BODY_MOON = 301

# File packing indexes
PACK_SUN = 0
PACK_VENUS = 1
PACK_BEAM = 2
PACK_EARTH = 3
PACK_MOON = 4
PACK_MARS = 5
PACK_JUPITER = 6
PACK_SATURN = 7
PACK_MOON_DIRECT = 8

SOLAR_SYSTEM_FILENAME = "output/solar.bin"
SOLAR_CATALOG_FILENAME = "output/solar-catalog.bin"
SOLAR_SYSTEM_D_FILENAME = "output/solard.bin"
STAR_FILE = f"output/stars.bin"
STAR_CATALOG_FILE = f"output/stars-catalog.bin"
