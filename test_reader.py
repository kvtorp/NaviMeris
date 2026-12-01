import struct
from struct import calcsize

import numpy as np
from jplephem.spk import SPK

from jplephem.calendar import compute_calendar_date

from checksum import UbxChecksum
from constants import *


# Major Navigational Physical Bodies & Moons

def read_exact(f, n):
    buf = bytearray(n)
    view = memoryview(buf)
    got = 0
    attempts = 0
    while got < n:
        r = f.readinto(view[got:])
        if r == 0:
            attempts = attempts + 1

            if attempts > 10:
                raise EOFError(f"expected {n} bytes, got {got}")
            continue

        got += r

#    print(buf.hex(' '))
    return bytes(buf)

def evaluate_chebyshev_clenshaw(normalized_time, coefficients):
    """Evaluate a Chebyshev series (and its derivative) via Clenshaw's
    recurrence, at domain position normalized_time in [-1, 1]."""
    two_x = 2.0 * normalized_time

# Rolling Clenshaw recurrence state for the position series:
# b_position holds b_{k+1}, b_pos_prev holds b_{k+2} from the standard
# recurrence b_k = 2x*b_{k+1} - b_{k+2} + c_k.

    b_position = 0.0
    b_position_previous = 0.0

    b_velocity = 0.0
    b_velocity_previous = 0.0

    # Clenshaw loop running backwards from the top degree down to 1
    for i in range(len(coefficients) - 1, 0, -1):
        b_position_memory = b_position
        b_velocity_memory = b_velocity

        # Step 1: Update Derivative states (must use current position state 'b_position')
        b_velocity = two_x * b_velocity - b_velocity_previous + 2.0 * b_position
        b_velocity_previous = b_velocity_memory

        # Step 2: Update Position states
        b_position = two_x * b_position - b_position_previous + coefficients[i]
        b_position_previous = b_position_memory


    # Final combination steps for position
    position = normalized_time * b_position - b_position_previous + coefficients[0]

    # Final combination steps for raw derivative
    time_scale = 2.0 / 86400
    # Step 3: Apply the time-scaling factor to get real-world velocity units
    # dx/dt = (dx/d_tau) * (d_tau/dt) where d_tau/dt = 2.0 / interval_seconds
    speed = (b_position + normalized_time * b_velocity - b_velocity_previous) * time_scale

    return position, speed

def get_correct_segment(kernel, center, target, target_jd):
    """
    Manually scans all file segments to find the exact time-bound match.
    Bypasses the jplephem dictionary overwrite limitation.
    """
    for segment in kernel.segments:
        # Check if this segment handles our specific body pair
        if segment.center == center and segment.target == target:
            # Check if our requested date actually falls inside this block's timeline
            if segment.start_jd <= target_jd <= segment.end_jd:
                return segment

    raise ValueError(f"No segment found in kernel covering Julian Date {target_jd}")


solar_kernel = SPK.open("de440.bsp")


header_checksum = UbxChecksum()

input_file = open(SOLAR_SYSTEM_FILENAME, "rb")

( file_type,  ) = struct.unpack("<B", header_checksum.update(read_exact(input_file, calcsize("<B"))))

if file_type == 1:
    print("Solar system file")
else:
    print("File type mismatch")



julian_start, days = struct.unpack("<iH", header_checksum.update(read_exact(input_file, calcsize("<iH"))))
print(julian_start)
print(days)
check_a_read, check_b_read = struct.unpack("<BB", read_exact(input_file, calcsize("<BB")))
check_a_computed, check_b_computed = header_checksum.digest()

if check_a_read == check_a_computed and check_b_read == check_b_computed:
    print("Header checksum OK")
else:
    print("Header checksum Fail")

# print( julian_start )
# print( days )
# print( compute_calendar_date(julian_start) )
# print( compute_calendar_date(julian_start + days) )
TT_OFFSET = (69.184 / ( 60 * 60 * 24))


for body in range(8):
    # print(f"Body {body}")
    if body == PACK_SUN:
        segment = get_correct_segment(solar_kernel, center=BARY_SOLAR_SYSTEM, target=BODY_SUN, target_jd=julian_start)
    elif body == PACK_VENUS:
        segment = get_correct_segment(solar_kernel, center=BARY_SOLAR_SYSTEM, target=BARY_VENUS, target_jd=julian_start)
    elif body == PACK_BEAM:
        segment = get_correct_segment(solar_kernel, center=BARY_SOLAR_SYSTEM, target=BARY_EARTH_MOON, target_jd=julian_start)
    elif body == PACK_EARTH:
        segment = get_correct_segment(solar_kernel, center=BARY_EARTH_MOON, target=BODY_EARTH, target_jd=julian_start)
    elif body == PACK_MOON:
        segment = get_correct_segment(solar_kernel, center=BARY_EARTH_MOON, target=BODY_MOON, target_jd=julian_start)
    elif body == PACK_MARS:
        segment = get_correct_segment(solar_kernel, center=BARY_SOLAR_SYSTEM, target=BARY_MARS, target_jd=julian_start)
    elif body == PACK_JUPITER:
        segment = get_correct_segment(solar_kernel, center=BARY_SOLAR_SYSTEM, target=BARY_JUPITER, target_jd=julian_start)
    elif body == PACK_SATURN:
        segment = get_correct_segment(solar_kernel, center=BARY_SOLAR_SYSTEM, target=BARY_SATURN, target_jd=julian_start)
    else:
        print(f"Unknown body {int(body)}")

    for d in range(days):
        record_checksum = UbxChecksum()
        body_read, day_read = struct.unpack("<BH", record_checksum.update(read_exact(input_file, calcsize("<BH"))))

        eight_Fs = "<8f"

        read_bytes = read_exact(input_file, calcsize(eight_Fs))
        cxs = struct.unpack(eight_Fs, record_checksum.update(read_bytes))
        read_bytes = read_exact(input_file, calcsize(eight_Fs))
        cys = struct.unpack(eight_Fs, record_checksum.update(read_bytes))
        read_bytes = read_exact(input_file, calcsize(eight_Fs))
        czs = struct.unpack(eight_Fs, record_checksum.update(read_bytes))

        read_checksum = read_exact(input_file, calcsize("<BB"))
        check_a_read, check_b_read = struct.unpack("<BB", read_checksum)
        check_a_computed, check_b_computed = record_checksum.digest()

        if check_a_read != check_a_computed or check_b_read != check_b_computed:
            print(f"Body {body} day {d}: Record checksum Fail")
            continue

        # print("x:", end = "")
        pvx = evaluate_chebyshev_clenshaw(-1, cxs)
        # print("y:", end = "")
        pvy = evaluate_chebyshev_clenshaw(-1, cys)
        # print("z:", end = "")
        pvz = evaluate_chebyshev_clenshaw(-1, czs)

        max_diff = 1e-7
        position = segment.compute(julian_start + d + TT_OFFSET)
        difference = np.linalg.norm([pvx[0] - position[0], pvy[0] - position[1], pvz[0] - position[2]]) / np.linalg.norm(position)
        if difference > max_diff:
            print(f"Excess position error for body {body} day {d}: {difference}")

        pvx = evaluate_chebyshev_clenshaw(0, cxs)
        # print("y:", end = "")
        pvy = evaluate_chebyshev_clenshaw(0, cys)
        # print("z:", end = "")
        pvz = evaluate_chebyshev_clenshaw(0, czs)

        position = segment.compute(julian_start + d + TT_OFFSET + 0.5)
        difference = np.linalg.norm([pvx[0] - position[0], pvy[0] - position[1], pvz[0] - position[2]]) / np.linalg.norm(position)
        if difference > max_diff:
            print(f"Excess position error for body {body} day {d}: {difference}")

        pvx = evaluate_chebyshev_clenshaw(1, cxs)
        # print("y:", end = "")
        pvy = evaluate_chebyshev_clenshaw(1, cys)
        # print("z:", end = "")
        pvz = evaluate_chebyshev_clenshaw(1, czs)

        position = segment.compute(julian_start + d + TT_OFFSET+ 1)
        difference = np.linalg.norm([pvx[0] - position[0], pvy[0] - position[1], pvz[0] - position[2]]) / np.linalg.norm(position)
        if difference > max_diff:
            print(f"Excess position error for body {body} day {d}: {difference}")



input_file.close()

##############################



#########################
def read_structure(file, pattern, checksum_calculator):
    return struct.unpack(pattern, checksum_calculator(file.read(calcsize(pattern))))



CATALOG_HEADER = "<BB"
CATALOG_RECORD = "<B16s"
POSITIONS_HEADER = "<BBIB"
POSITIONS_COORDINATES = "<BBffff"
CHECKSUM_BYTES = "<BB"

input_file = open(STAR_CATALOG_FILE, "rb")

header_checksum = UbxChecksum()
file_type, num_stars = read_structure( input_file, CATALOG_HEADER, lambda a : header_checksum.update(a) )
check_a_read, check_b_read = read_structure( input_file, CHECKSUM_BYTES, lambda a : a )
check_a_computed, check_b_computed = header_checksum.digest()

if file_type == 2:
    print(f"{STAR_CATALOG_FILE} is a star catalog")
else:
    print(f"{STAR_CATALOG_FILE} is not a star catalog")

if num_stars > 126:
    print(f"Too many stars in catalog: {num_stars}, only 126 allowed. See data-pipeline.md: STAR_BIT/STAR_INVALID collision at STAR(127)")

if check_a_read != check_a_computed or check_b_read != check_b_computed:
    print("Catalog header checksum Fail")

print(f"Catalog header OK, {num_stars} expected")

for star_index in range(num_stars):
    record_checksum = UbxChecksum()
    read_star_index, star_name = read_structure(input_file, CATALOG_RECORD, lambda a: record_checksum.update(a))
    check_a_read, check_b_read = read_structure(input_file, CHECKSUM_BYTES, lambda a: a)
    check_a_computed, check_b_computed = record_checksum.digest()
    if check_a_read != check_a_computed or check_b_read != check_b_computed:
        print(f"Catalog record {star_index} checksum Fail")
        continue
    if star_index != read_star_index:
        print(f"Index mismatch: {star_index} != {int(read_star_index)}")
#    print(f"{int(read_star_index)}: {star_name}")

input_file.close()

####################################################

# header for star positions:
# type 3, unsigned byte
# number of stars, unsigned byte
# Start year, unsigned int
# Number of years/positions, unsigned byte
# header checksum

input_file = open(STAR_FILE, "rb")

header_checksum = UbxChecksum()
file_type, num_stars, start_year, num_years = read_structure( input_file, POSITIONS_HEADER, lambda a : header_checksum.update(a) )
check_a_read, check_b_read = read_structure( input_file, CHECKSUM_BYTES, lambda a : a )
check_a_computed, check_b_computed = header_checksum.digest()

if file_type == 3:
    print(f"{STAR_FILE} is a star positions file")
else:
    print(f"{STAR_FILE} is not a star positions file")
if check_a_read != check_a_computed or check_b_read != check_b_computed:
    print("Star positions header checksum Fail")

print(f"Star positions OK, {num_stars} stars expected, starting in year {start_year} and having {num_years} years of records")

for star_index in range(num_stars):
    for year in range(num_years):
        record_checksum = UbxChecksum()

        # Star position
        # Star index, byte
        # Year offset, byte
        # x, y, z, distance, floats
        read_star_index, year_offset, x, y, z, d = read_structure(input_file, POSITIONS_COORDINATES, lambda a: record_checksum.update(a))
        check_a_read, check_b_read = read_structure(input_file, CHECKSUM_BYTES, lambda a: a)
        check_a_computed, check_b_computed = record_checksum.digest()
        if check_a_read != check_a_computed or check_b_read != check_b_computed:
            print(f"Position record {star_index}/{year} checksum Fail")
            continue
        if star_index != read_star_index:
            print(f"Index mismatch: {star_index} != {int(read_star_index)}")
        if year != year_offset:
            print(f"Year mismatch: {year} != {int(year_offset)}")

input_file.close()

segment = get_correct_segment(solar_kernel, center=BARY_SOLAR_SYSTEM, target=BARY_JUPITER, target_jd=julian_start)
position = segment.compute(2461297.416667 + TT_OFFSET)
print("Jupiter")
print(position)


segment = get_correct_segment(solar_kernel, center=BARY_SOLAR_SYSTEM, target=BARY_EARTH_MOON, target_jd=julian_start)
position = segment.compute(2461297.416667 + TT_OFFSET)
segment = get_correct_segment(solar_kernel, center=BARY_EARTH_MOON, target=BODY_EARTH, target_jd=julian_start)
position2 = segment.compute(2461297.416667 + TT_OFFSET)

position = position + position2
print("Earth")
print(position)

