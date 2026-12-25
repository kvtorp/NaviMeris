"""
The magnetic model, magnetic.bin: the World Magnetic Model's Gauss coefficients and their yearly change, for the
magnetic variation of a place (NaviFication decisions/magnetic.toml, formats/magnetic_model.toml). Read from the
coefficient file in NOAA's archive, a record for each degree n and order m, n the slower. The same in every set: the
span is the model's own, its epoch and the years it is made for.

check() runs the model as the file holds it, by NaviFication's navification.models.wmm, which the firmware follows,
against NOAA's test values in the same archive.
"""

from generated.formats import LAYOUTS
from navification.fetch import source_path
from navification.models import wmm

MODEL = LAYOUTS["magnetic_model"]


def read_model(magnetic, definitions):
    archive = source_path(magnetic.source, definitions)
    return wmm.parse_cof(wmm.read_archive(archive, magnetic.coefficients)), archive


def model_file(magnetic, definitions):
    """The header and the records of magnetic.bin."""
    model, _ = read_model(magnetic, definitions)
    header = MODEL.new_header(model=model.name, epoch=model.epoch, valid_until=model.epoch + magnetic.valid_years,
                              reference_radius=magnetic.reference_radius, degree=model.degree,
                              num_coefficients=len(model.coefficients))
    records = [MODEL.record(order=wmm.order(c.n, c.m), n=c.n, m=c.m, g=c.g, h=c.h, g_dot=c.g_dot, h_dot=c.h_dot)
               for c in model.coefficients]
    return header, records


def model_of(header, records):
    """The model as a file holds it, for navification.models.wmm."""
    coefficients = tuple(wmm.Coefficient(r.n, r.m, r.g, r.h, r.g_dot, r.h_dot) for r in records)
    return wmm.Model(header.model, header.epoch, "", coefficients)


def check(magnetic, definitions, header, records):
    """The file's problems: its records each in the place its n and m give, the count its degree makes, and the field
    it gives at NOAA's test values within test_field of theirs."""
    problems = []
    places = [(r.order, r.n, r.m) for r in records]
    expected = [(wmm.order(n, m), n, m) for n in range(1, header.degree + 1) for m in range(n + 1)]

    if places != expected or header.num_coefficients != header.degree * (header.degree + 3) // 2:
        problems.append(f"magnetic model: the records are not n = 1 to {header.degree}, m = 0 to n, in order, "
                        f"{header.num_coefficients} of them")
        return problems

    if any(r.m == 0 and (r.h or r.h_dot) for r in records):
        problems.append("magnetic model: an h of order 0 is not 0")

    _, archive = read_model(magnetic, definitions)
    values = wmm.parse_test_values(wmm.read_archive(archive, magnetic.test_values))
    field_error, declination_error = wmm.largest_error(model_of(header, records), header.reference_radius, values)
    print(f"Magnetic  {header.model}, epoch {header.epoch} to {header.valid_until}, degree {header.degree}: "
          f"{len(values)} test values, the field within {field_error:.1e} nT, the declination {declination_error:.4f}"
          f" degrees of the printed values")

    if field_error > magnetic.test_field:
        problems.append(f"magnetic model: the field is {field_error:.1e} nT off NOAA's test values, more than "
                        f"{magnetic.test_field}")

    return problems
