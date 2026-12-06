"""Version strings, and reading versions out of Windows executables without Windows APIs."""

from __future__ import annotations

import mmap
import os
import re
import struct
from typing import Optional

# ---------------------------------------------------------------------------------------------------------
# comparing versions


def _parts(version: str) -> list[tuple[int, str]]:
    """'0.29.3' / '2.2.2a' / 'v1.11.240.0' -> comparable parts. Trailing '.0' parts don't count."""
    parts: list[tuple[int, str]] = []
    for seg in re.split(r"[.\-]", re.sub(r"^[vV]", "", version.strip())):
        m = re.match(r"^(\d+)(.*)$", seg)
        if m:
            parts.append((int(m.group(1)), m.group(2).lower()))
        elif seg:
            parts.append((-1, seg.lower()))
    while len(parts) > 1 and parts[-1] == (0, ""):
        parts.pop()
    return parts


def compare(a: str, b: str) -> int:
    """-1 if a is older than b, 0 if the same, 1 if newer."""
    pa, pb = _parts(a), _parts(b)
    for i in range(max(len(pa), len(pb))):
        x = pa[i] if i < len(pa) else (0, "")
        y = pb[i] if i < len(pb) else (0, "")
        if x != y:
            return -1 if x < y else 1
    return 0


def base(version: str) -> str:
    """'2.2.2a' -> '2.2.2' (drops a hotfix letter suffix)."""
    return re.sub(r"[A-Za-z]+$", "", version)


def pretty(version: Optional[str]) -> str:
    """'0.29.0.0' -> '0.29.0' for display; keeps at least three parts."""
    if not version:
        return "-"
    return re.sub(r"^(\d+\.\d+\.\d+)\.0$", r"\1", version)


# ---------------------------------------------------------------------------------------------------------
# reading Windows executables (works on any OS: the file is parsed directly)

_cache: dict[tuple[str, int, int], dict] = {}
_VS_KEY = "VS_VERSION_INFO".encode("utf-16-le")
_FIXED_SIG = struct.pack("<I", 0xFEEF04BD)


def _pe_info(path: str) -> dict:
    st = os.stat(path)
    key = (os.path.normcase(os.path.abspath(path)), st.st_mtime_ns, st.st_size)
    hit = _cache.get(key)
    if hit is not None:
        return hit
    info: dict = {"version": None, "timestamp": None}
    with open(path, "rb") as f:
        if st.st_size >= 64:
            with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
                # COFF link time: 'MZ' ... e_lfanew -> 'PE\0\0', machine(2), sections(2), TimeDateStamp(4)
                if m[:2] == b"MZ":
                    off = struct.unpack_from("<I", m, 0x3C)[0]
                    if off + 12 <= len(m) and m[off:off + 4] == b"PE\0\0":
                        ts = struct.unpack_from("<I", m, off + 8)[0]
                        # Reproducible builds store a hash here, not a time: only keep plausible dates.
                        if 946684800 <= ts <= 4102444800:      # 2000-01-01 .. 2100-01-01
                            info["timestamp"] = ts
                # File version: the VS_FIXEDFILEINFO that follows the "VS_VERSION_INFO" key.
                pos = m.find(_VS_KEY)
                while pos != -1:
                    sig = m.find(_FIXED_SIG, pos, pos + len(_VS_KEY) + 16)
                    if sig != -1 and sig + 16 <= len(m):
                        ms, ls = struct.unpack_from("<II", m, sig + 8)
                        info["version"] = (ms >> 16, ms & 0xFFFF, ls >> 16, ls & 0xFFFF)
                        break
                    pos = m.find(_VS_KEY, pos + 2)
    _cache[key] = info
    return info


def pe_version(path: str) -> Optional[tuple[int, int, int, int]]:
    """The file version (major, minor, build, private) of an .exe/.dll, or None."""
    try:
        return _pe_info(path)["version"]
    except (OSError, ValueError, struct.error):
        return None


def pe_version_str(path: str) -> Optional[str]:
    v = pe_version(path)
    return ".".join(map(str, v)) if v else None


def pe_timestamp(path: str) -> Optional[int]:
    """When the .exe/.dll was built (Unix time), or None if missing or not a real date."""
    try:
        return _pe_info(path)["timestamp"]
    except (OSError, ValueError, struct.error):
        return None
