"""The language files of Tesseract: a number of parts behind a table that says where each one starts."""
import struct

_SETTINGS = 0   # the part that holds settings, one "name value" on each line


def with_setting(data, name, value) -> bytes:
    """The same language file with one setting more."""
    parts = _parts(data)
    before = (parts[_SETTINGS] or b"").rstrip(b"\n")
    parts[_SETTINGS] = before + b"\n" * bool(before) + f"{name} {value}\n".encode("ascii")
    return _joined(parts)


def _parts(data) -> list:
    """The parts of a language file, None for those that it does not have."""
    count = struct.unpack_from("<i", data)[0]
    if not 0 < count < 100:
        raise ValueError("not a language file")
    starts = struct.unpack_from(f"<{count}q", data, 4)
    ends = sorted(start for start in starts if start >= 0) + [len(data)]
    return [data[start:min(end for end in ends if end > start)] if start >= 0 else None for start in starts]


def _joined(parts) -> bytes:
    position, starts = 4 + 8 * len(parts), []
    for part in parts:
        starts.append(position if part else -1)
        position += len(part or b"")
    return struct.pack(f"<i{len(parts)}q", len(parts), *starts) + b"".join(part or b"" for part in parts)
