import os
import struct

import numpy as np
from jplephem.spk import SPK
from jplephem.calendar import compute_julian_day, compute_julian_date

from checksum import UbxChecksum
from constants import *
# =============================================================================
# CONFIGURATION & PARAMETERS
# =============================================================================

# Galilean Moons of Jupiter
BODY_IO = 501
BODY_EUROPA = 502
BODY_GANYMEDE = 503
BODY_CALLISTO = 504

#TARGET_BODY = BARY_EARTH_MOON  # 301 = Moon (Fastest moving, requires tight tracking)
#CENTER_BODY = BARY_SOLAR_SYSTEM  # Relative to Earth/Moon Barycenter
TARGET_BODY = BODY_JUPITER  # 301 = Moon (Fastest moving, requires tight tracking)
CENTER_BODY = BARY_JUPITER  # Relative to Earth/Moon Barycenter
START_YEAR = 2026  # Target window start year
END_YEAR = 2036  # Target window end year

# The official NASA JPL DE440 binary ephemeris file URL
DE440T_FILENAME = "de440.bsp"
JUPITER_FILENAME = "jup365.bsp"
MARS_FILENAME = "mar099.bsp"
SATURN_FILENAME = "sat480.bsp"

print(2451545)
print(compute_julian_date(2000, 1, 1))
print(compute_julian_day(2000, 1, 1))

# =============================================================================
# STEP 1: DOWNLOAD THE OFFICIAL DE440 BINARY
# =============================================================================
if not os.path.exists(DE440T_FILENAME):
    print(f"[e] No ephemeris file found at '{DE440T_FILENAME}'")
    exit()

# Initialize the SPK kernel parser
solar_kernel = SPK.open(DE440T_FILENAME)
#mars_kernel = SPK.open(MARS_FILENAME)
#jupiter_kernel = SPK.open(JUPITER_FILENAME)
#saturn_kernel = SPK.open(SATURN_FILENAME)

# print(mars_kernel)
# print(saturn_kernel)

# =============================================================================
# STEP 2: CONVERT CALENDAR YEARS TO JULIAN DATES
# =============================================================================
# Convert calendar dates to Julian Dates (JD)
# January 1, 2026 12:00:00 UTC = JD 2461042.0
# January 1, 2027 12:00:00 UTC = JD 2461407.0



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


TT_OFFSET = (69.184 / ( 60 * 60 * 24))

def extract(kernel, center, target, pack_id, jd_start, total_days, output):
    # We will use a 7th-degree polynomial per 1-day block (8 coefficients total).
    # This provides sub-arcsecond precision for the Moon across 24 hours.
    POLY_DEGREE = 7
    COEFFS_PER_AXIS = POLY_DEGREE + 1  # N + 1 coefficients (C0 to C7)

    # Write Header out
    # f_out.write(struct.pack("<IdII", TARGET_BODY, jd_start, total_days, POLY_DEGREE))

    # Identify the specific sub-segment in the DE440 file
    segment = get_correct_segment(kernel, center = center, target = target, target_jd = jd_start)

    # Loop over every single day in our target window
    for day_idx in range(total_days):
        record_checksum = UbxChecksum()

        current_jd_start = jd_start + day_idx

        output.write(record_checksum.update(struct.pack("<BH", pack_id, day_idx)))

        # Pull high-precision sample points from JPL for this 24-hour block
        # We sample N+1 points Chebyshev Gauss-Lobatto nodes for perfect fitting
        steps = np.cos(np.pi * np.arange(COEFFS_PER_AXIS) / POLY_DEGREE)
        # Map steps from [-1, 1] up to our specific Julian Date day window
        sample_jds = current_jd_start + TT_OFFSET + 0.5 * (steps + 1.0)
        if day_idx == 0:
            print(sample_jds)

        # Compute exact positions (X, Y, Z coordinates in kilometers) from DE440
        positions = segment.compute(sample_jds)

        # --- WHAT THE EXTRACTED JPL DATA LOOKS LIKE (Raw Matrix Shape: 3 x 8) ---
        # positions[0] = [ X_at_t0, X_at_t1, X_at_t2, ... X_at_t7 ] (Kilometers)
        # positions[1] = [ Y_at_t0, Y_at_t1, Y_at_t2, ... Y_at_t7 ]
        # positions[2] = [ Z_at_t0, Z_at_t1, Z_at_t2, ... Z_at_t7 ]
        """if day_idx == 0:
            print(sample_jds)
            print(f"x:{positions[0][len(sample_jds) -1]}")
            print(f"y:{positions[1][len(sample_jds) -1]}")
            print(f"z:{positions[2][len(sample_jds) -1]}")"""

        # Fit Chebyshev coefficients independently for X, Y, and Z axes
        axis_coefficients = []
        for axis in range(3):
            # Perform a Fast Discrete Cosine Transform type-I to yield Chebyshev coefficients
            raw_signal = positions[axis]
            # Mathematical transformation to extract C0, C1... C7
            coefficients = np.zeros(COEFFS_PER_AXIS)
            for j in range(COEFFS_PER_AXIS):
                sum_val = 0.0
                for k in range(COEFFS_PER_AXIS):
                    # Edge weight factors for Gauss-Lobatto integration boundaries
                    factor_k = 0.5 if (k == 0 or k == POLY_DEGREE) else 1.0
                    sum_val += factor_k * raw_signal[k] * np.cos(j * np.pi * k / POLY_DEGREE)
                factor_j = 0.5 if (j == 0 or j == POLY_DEGREE) else 1.0
                coefficients[j] = (2.0 / POLY_DEGREE) * factor_j * sum_val

            axis_coefficients.append(coefficients)

        # --- VISUALIZING THE RESULTING BLOCK PACKING FOR ONE DAY ---
        # Each day entry contains: X_Coeffs[0..7], Y_Coeffs[0..7], Z_Coeffs[0..7]
        # Sliced into compact 32-bit floats (4 bytes each) instead of heavy 64-bit doubles.
        # Total daily payload size: 3 axes * 8 coefficients * 4 bytes = 96 bytes/day.

        for axis in range(3):
            for coefficient in axis_coefficients[axis]:
                # Pack as little-endian 32-bit float ('f') for the ESP32-S3 hardware FPU
                output.write(record_checksum.update(struct.pack("<f", float(coefficient))))

        output.write(record_checksum.digest())


def extract_moon(kernel, jd_start, total_days):
    # We will use a 7th-degree polynomial per 1-day block (8 coefficients total).
    # This provides sub-arcsecond precision for the Moon across 24 hours.
    POLY_DEGREE = 7
    COEFFS_PER_AXIS = POLY_DEGREE + 1  # N + 1 coefficients (C0 to C7)

    # Write Header out
    # f_out.write(struct.pack("<IdII", TARGET_BODY, jd_start, total_days, POLY_DEGREE))

    # Identify the specific sub-segment in the DE440 file
    beam_segment = get_correct_segment(kernel, BARY_SOLAR_SYSTEM, BARY_EARTH_MOON, jd_start)
    moon_segment = get_correct_segment(kernel, BARY_EARTH_MOON, BODY_MOON, jd_start)

    # Loop over every single day in our target window
    for day_idx in range(total_days):

        current_jd_start = jd_start + day_idx

        # Pull high-precision sample points from JPL for this 24-hour block
        # We sample N+1 points Chebyshev Gauss-Lobatto nodes for perfect fitting
        steps = np.cos(np.pi * np.arange(COEFFS_PER_AXIS) / POLY_DEGREE)
        # Map steps from [-1, 1] up to our specific Julian Date day window
        sample_jds = current_jd_start + 0.5 * (steps + 1.0)

        # Compute exact positions (X, Y, Z coordinates in kilometers) from DE440
        beam_positions = beam_segment.compute(sample_jds)
        moon_positions = moon_segment.compute(sample_jds)
        positions = beam_positions + moon_positions

        # --- WHAT THE EXTRACTED JPL DATA LOOKS LIKE (Raw Matrix Shape: 3 x 8) ---
        # positions[0] = [ X_at_t0, X_at_t1, X_at_t2, ... X_at_t7 ] (Kilometers)
        # positions[1] = [ Y_at_t0, Y_at_t1, Y_at_t2, ... Y_at_t7 ]
        # positions[2] = [ Z_at_t0, Z_at_t1, Z_at_t2, ... Z_at_t7 ]
        """if day_idx == 0:
            print(sample_jds)
            print(f"x:{positions[0][len(sample_jds) -1]}")
            print(f"y:{positions[1][len(sample_jds) -1]}")
            print(f"z:{positions[2][len(sample_jds) -1]}")"""

        # Fit Chebyshev coefficients independently for X, Y, and Z axes
        axis_coefficients = []
        for axis in range(3):
            # Perform a Fast Discrete Cosine Transform type-I to yield Chebyshev coefficients
            raw_signal = positions[axis]
            # Mathematical transformation to extract C0, C1... C7
            coefficients = np.zeros(COEFFS_PER_AXIS)
            for j in range(COEFFS_PER_AXIS):
                sum_val = 0.0
                for k in range(COEFFS_PER_AXIS):
                    # Edge weight factors for Gauss-Lobatto integration boundaries
                    factor_k = 0.5 if (k == 0 or k == POLY_DEGREE) else 1.0
                    sum_val += factor_k * raw_signal[k] * np.cos(j * np.pi * k / POLY_DEGREE)
                factor_j = 0.5 if (j == 0 or j == POLY_DEGREE) else 1.0
                coefficients[j] = (2.0 / POLY_DEGREE) * factor_j * sum_val

            axis_coefficients.append(coefficients)

        # --- VISUALIZING THE RESULTING BLOCK PACKING FOR ONE DAY ---
        # Each day entry contains: X_Coeffs[0..7], Y_Coeffs[0..7], Z_Coeffs[0..7]
        # Sliced into compact 32-bit floats (4 bytes each) instead of heavy 64-bit doubles.
        # Total daily payload size: 3 axes * 8 coefficients * 4 bytes = 96 bytes/day.



###
# File structure
# Header structure
# File type byte
# Julian date of first record - int
# Number of days in file - unsigned short
# UBX checksum of header data
# Records
#   Record structure:
#   Body byte 0 1
#   Jdays since start of file short 1 2
# 3*8 coefficients, floats 3 96
# two-byte ubx style checksum 99 2
#
# UBX checksum of entire file up to this last one
###

jd_start = compute_julian_day(START_YEAR, 1, 1)
jd_end = compute_julian_day(END_YEAR, 1, 1)
total_days = int(jd_end - jd_start)

print(f"[*] Slicing data from JD {jd_start} to JD {jd_end} ({total_days} days)...")

# Open a binary file to write out custom layout for Cardputer PSRAM
output_file = open(SOLAR_SYSTEM_FILENAME, "wb")
header_checksum = UbxChecksum()

# Header
# 1 signifies solar system data
output_file.write(header_checksum.update(struct.pack("<BiH", 1, jd_start, total_days)))
output_file.write(header_checksum.digest())

extract(solar_kernel, BARY_SOLAR_SYSTEM, BODY_SUN, PACK_SUN, jd_start, total_days, output_file)
extract(solar_kernel, BARY_SOLAR_SYSTEM, BARY_VENUS, PACK_VENUS, jd_start, total_days, output_file)
extract(solar_kernel, BARY_SOLAR_SYSTEM, BARY_EARTH_MOON, PACK_BEAM, jd_start, total_days, output_file)
extract(solar_kernel, BARY_EARTH_MOON, BODY_EARTH, PACK_EARTH, jd_start, total_days, output_file)
extract(solar_kernel, BARY_EARTH_MOON, BODY_MOON, PACK_MOON, jd_start, total_days, output_file)
extract(solar_kernel, BARY_SOLAR_SYSTEM, BARY_MARS, PACK_MARS, jd_start, total_days, output_file)
extract(solar_kernel, BARY_SOLAR_SYSTEM, BARY_JUPITER, PACK_JUPITER, jd_start, total_days, output_file)
extract(solar_kernel, BARY_SOLAR_SYSTEM, BARY_SATURN, PACK_SATURN, jd_start, total_days, output_file)

output_file.close()

print(f"[+] Success! Generated '{SOLAR_SYSTEM_FILENAME}'")
print(f"[*] Final File Size: {os.path.getsize(SOLAR_SYSTEM_FILENAME) / 1024:.2f} KB")
