#!/usr/bin/env python3
"""Developer tool: makes goupconverter/skeleton.fit from an activity file JustGoUp recorded
(or skeleton-higher.fit from one JustGoHigher recorded: give that name as the second argument).

  python3 make_skeleton.py JUSTGOUP-SESSION.fit
  python3 make_skeleton.py JUSTGOHIGHER-SESSION.fit skeleton-higher.fit

The skeleton keeps only what the converter needs: the file id (serial number
blanked; the converter puts in the user's watch), JustGoUp's developer data id
and field descriptions, and the layouts of the messages it writes. No session
data, no position, nothing personal.
"""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from goupconverter import fit  # noqa: E402

b = Path(sys.argv[1]).read_bytes()
hs, end, recs = fit.scan(b)
out = bytearray(b[:hs])
seen = set()
for r in recs:
    s, z, kind, g, lt, d = r
    chunk = bytearray(b[s:z])
    if g == 0 and kind == "data":
        fit.set_field(chunk, 0, d, 3, 0)          # serial number
        fit.set_field(chunk, 0, d, 4, 0)          # time created
    if g in (0, 206, 207) or (kind == "def" and g in (21, 20, 19, 18, 34) and g not in seen):
        out += chunk
        if kind == "def":
            seen.add(g)
struct.pack_into("<I", out, 4, len(out) - hs)
if hs == 14:
    struct.pack_into("<H", out, 12, fit.crc16(out[:12]))
out += struct.pack("<H", fit.crc16(out))
dst = Path(__file__).parent / "goupconverter" / (sys.argv[2] if len(sys.argv) > 2 else "skeleton.fit")
dst.write_bytes(out)
print(dst, len(out), "bytes")
