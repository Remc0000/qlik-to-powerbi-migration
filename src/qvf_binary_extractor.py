"""
Custom extractor for the modern Qlik Sense binary QVF container (FileFormat 12000).

The classic Qlik-To-PowerBI tool only reads ZIP-based QVFs or JSON exports.
Newer Qlik Sense apps are stored as a proprietary binary container whose
embedded objects are individual zlib (78 xx header) streams of JSON ("gzjson").
This module scans the binary, decompresses every zlib stream, parses the JSON,
and classifies objects by their Qlik qType.
"""
from __future__ import annotations

import json
import re
import zlib
from pathlib import Path
from typing import Dict, List, Any

ZLIB_HEADERS = (b"\x78\x01", b"\x78\x9c", b"\x78\xda", b"\x78\x5e")


def find_zlib_offsets(data: bytes) -> List[int]:
    offsets = set()
    for header in ZLIB_HEADERS:
        for m in re.finditer(re.escape(header), data):
            offsets.add(m.start())
    return sorted(offsets)


def inflate_at(data: bytes, offset: int) -> bytes | None:
    """Try to inflate a zlib stream starting at offset. Returns bytes or None."""
    try:
        d = zlib.decompressobj(zlib.MAX_WBITS)
        out = d.decompress(data[offset:])
        if len(out) > 2:
            return out
    except Exception:
        return None
    return None


def extract_json_objects(qvf_path: str | Path) -> List[Dict[str, Any]]:
    """Return a list of every JSON object embedded in the binary QVF."""
    data = Path(qvf_path).read_bytes()
    objects: List[Dict[str, Any]] = []
    for off in find_zlib_offsets(data):
        raw = inflate_at(data, off)
        if not raw:
            continue
        stripped = raw.lstrip()
        if stripped[:1] != b"{":
            continue
        try:
            # Payloads carry a trailing byte after the JSON; raw_decode
            # parses only the leading JSON value and ignores the remainder.
            text = stripped.decode("utf-8", "strict")
            obj, _end = json.JSONDecoder().raw_decode(text)
        except Exception:
            continue
        if isinstance(obj, dict):
            obj["__offset__"] = off
            objects.append(obj)
    return objects


def qtype_of(obj: Dict[str, Any]) -> str:
    """Best-effort qType classification for a recovered object."""
    if isinstance(obj.get("qInfo"), dict) and obj["qInfo"].get("qType"):
        return obj["qInfo"]["qType"]
    meta = obj.get("qMetaData")
    if isinstance(meta, dict) and meta.get("qType"):
        return meta["qType"]
    root = obj.get("qRoot")
    if isinstance(root, dict):
        prop = root.get("qProperty", {})
        info = prop.get("qInfo", {}) if isinstance(prop, dict) else {}
        if info.get("qType"):
            return info["qType"]
    return "unknown"


if __name__ == "__main__":
    import sys
    from collections import Counter

    if len(sys.argv) < 2:
        print("usage: python qvf_binary_extractor.py <app.qvf>")
        raise SystemExit(2)
    path = sys.argv[1]
    objs = extract_json_objects(path)
    counts = Counter(qtype_of(o) for o in objs)
    print(f"Recovered {len(objs)} JSON objects")
    print("--- qType inventory ---")
    for t, c in counts.most_common():
        print(f"  {c:3d}  {t}")
