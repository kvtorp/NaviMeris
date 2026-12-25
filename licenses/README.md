# Licences and acknowledgements

NaviMeris itself is under the MIT licence, in `LICENSE` at the top of the repository. It is built on the work of
others. Nothing of theirs is copied into this repository: the Python packages are
installed from `requirements.txt`, and the source data is downloaded into the NaviFication source cache. So there are
no licence texts to ship here; this file says what is used, under which licence, and acknowledges the data the card
files are made from.

## Python packages

| Package | What for | Licence |
|---|---|---|
| **jplephem** (Brandon Rhodes) | reading the JPL kernel: the segments, and positions at the sample times | MIT |
| **Skyfield** (Brandon Rhodes) | the stars: the Hipparcos catalogue, the timescale, and positions seen from the solar system barycentre | MIT |
| **NumPy** | the sample times and the checks of the series | BSD 3-clause |
| **pandas** | the Hipparcos catalogue as a table, read by Skyfield | BSD 3-clause |
| **Unidecode** (Tomaž Šolc) | the names of the collections' places in ASCII, as the device shows them | GPL 2 or later |

Unidecode is the one package under a copyleft licence. It is imported, never copied in: NaviMeris's own code stays
MIT, which the GPL allows a program to use it with, and what it makes, the collections' names, is data the GPL does not
reach. It was chosen over the ISC-licensed anyascii for its Greek (Φάρος Σουνίου: Pharos Souniou, against Faros
Soynioy).

The shared definitions, NaviFication, are a git submodule, and use the Python standard library only.

## Data

Made into the card files, which carry what the device needs of it:

- **JPL Planetary and Lunar Ephemerides DE440**, from the Jet Propulsion Laboratory, California Institute of
  Technology, for NASA. Park, R. S., Folkner, W. M., Williams, J. G., Boggs, D. H. (2021), "The JPL Planetary and
  Lunar Ephemerides DE440 and DE441", The Astronomical Journal 161:105.
- **The Hipparcos Catalogue**, European Space Agency (1997), The Hipparcos and Tycho Catalogues, ESA SP-1200,
  through the CDS, Strasbourg (catalogue I/239).
- **The World Magnetic Model 2025**, NOAA National Centers for Environmental Information and the British Geological
  Survey: its coefficients and test values, for the magnetic model. In the public domain: "The WMM source code is in
  the public domain and not licensed or under copyright" (ncei.noaa.gov/products/world-magnetic-model).
  "The US/UK World Magnetic Model for 2025-2030: Technical Report", NOAA NCEI (2024),
  doi:10.25923/prbc-s316. Material of the US Government (17 U.S.C. 403).

- **OpenStreetMap**, © OpenStreetMap contributors, under the Open Database License (ODbL 1.0,
  https://opendatacommons.org/licenses/odbl/1-0/), through QLever (University of Freiburg): the lighthouses and lights of the
  collections. A collection is a derived database of OpenStreetMap, and is offered under the ODbL, with this
  attribution; the device must say where it comes from wherever it shows one.

Which copy of each was used is recorded in NaviFication's `sources.toml`, by size and SHA-256.

## Methods and values

- Kervella, P., Mignard, F., Mérand, A., Thévenin, F. (2016), "Close stellar conjunctions of α Centauri A and B until
  2050", Astronomy & Astrophysics 594, A107. The orbit of α Centauri B around A and the masses, for Rigil Kentaurus
  (NaviFication, `navification/models/alpha_centauri.py`).
- Kervella, P., Thévenin, F., Lovis, C. (2017), "Proxima's orbit around α Centauri", Astronomy & Astrophysics 598, L7.
  The position, proper motion, parallax and radial velocity of the α Centauri A-B barycentre (the same model).
- The Chebyshev series are fitted at the Chebyshev-Gauss-Lobatto points of each day, by a discrete cosine transform
  of type I (`planets.py`), the standard construction of an interpolating Chebyshev series.
