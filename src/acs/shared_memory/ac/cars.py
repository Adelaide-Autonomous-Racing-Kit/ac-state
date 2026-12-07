"""
Layout of the car table that the AARKCars Lua app (Custom Shaders Patch) publishes each graphics frame in the
shared memory file `Local\\AARK_cars`, giving every car in the session, not just the player's.

A header (version, render frame, car count, padding) is followed by MAX_CARS fixed size records, one per car in
index order (0 is the player). Each record holds the car's index, its 4x4 `bodyTransform` (the transform the game
applies to the car's 3D model, row major with the translation in the last row, so points transform as row
vectors), its car ID (the folder name under content/cars) and the file name of its main 3D model (LOD_0 in the
car's lods.ini), both as null padded UTF-8.

Without Custom Shaders Patch the app does not run and the table stays zeroed (version 0), so there is no car
table. `trim` keeps the header and the live records only, which is how the table is sent and recorded.
"""

import struct

MEMORY_NAME = "Local\\AARK_cars"
VERSION = 1
MAX_CARS = 64
NAME_BYTES = 64

HEADER_DTYPE = [
    ("version", "<i4"),
    ("frame", "<i4"),
    ("count", "<i4"),
    ("padding", "<i4"),
]
CAR_DTYPE = [
    ("index", "<i4"),
    ("transform", "<f4", (4, 4)),
    ("id", f"S{NAME_BYTES}"),
    ("model", f"S{NAME_BYTES}"),
]

HEADER_BYTES = 16
CAR_BYTES = 4 + 16 * 4 + 2 * NAME_BYTES
TABLE_BYTES = HEADER_BYTES + MAX_CARS * CAR_BYTES

_header = struct.Struct("<iiii")


def trim(table: bytes) -> bytes:
    """The header and live records of a raw table, or no bytes when no table has been published."""
    version, _, count, _ = _header.unpack_from(table)
    if version != VERSION:
        return b""
    return table[: HEADER_BYTES + min(count, MAX_CARS) * CAR_BYTES]
