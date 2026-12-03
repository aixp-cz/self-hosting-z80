"""Intel HEX export and strict independent reader for ROM programming images."""
from __future__ import annotations


def _record(kind: int, address: int, data: bytes = b"") -> str:
    body = bytes((len(data), (address >> 8) & 255, address & 255, kind)) + data
    checksum = (-sum(body)) & 255
    return ":" + (body + bytes((checksum,))).hex().upper()


def encode_ihex(image: bytes, record_size: int = 16) -> str:
    if not 1 <= record_size <= 255:
        raise ValueError("record_size must be 1..255")
    if len(image) > 0x10000:
        raise ValueError("ROM image exceeds the 16-bit address space")
    lines = [_record(0, offset, image[offset:offset + record_size])
             for offset in range(0, len(image), record_size)]
    lines.append(_record(1, 0))
    return "\n".join(lines) + "\n"


def decode_ihex(text: str, expected_size: int | None = None, fill: int = 0xFF) -> bytes:
    """Parse Intel HEX while checking checksums, records, ranges and EOF."""
    if not 0 <= fill <= 255:
        raise ValueError("fill must be a byte")
    data: dict[int, int] = {}
    upper = 0
    eof = False
    for line_no, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        if eof:
            raise ValueError(f"data after EOF at line {line_no}")
        if not line.startswith(":") or len(line) % 2 != 1:
            raise ValueError(f"malformed Intel HEX line {line_no}")
        try:
            record = bytes.fromhex(line[1:])
        except ValueError as exc:
            raise ValueError(f"non-hex data at line {line_no}") from exc
        if len(record) < 5 or len(record) != record[0] + 5:
            raise ValueError(f"invalid byte count at line {line_no}")
        if sum(record) & 255:
            raise ValueError(f"checksum mismatch at line {line_no}")
        count, address, kind = record[0], (record[1] << 8) | record[2], record[3]
        payload = record[4:4 + count]
        if kind == 0:
            start = upper + address
            if start + count > 0x10000:
                raise ValueError(f"record exceeds 16-bit range at line {line_no}")
            for offset, value in enumerate(payload, start):
                if offset in data:
                    raise ValueError(f"overlapping record at line {line_no}")
                data[offset] = value
        elif kind == 1:
            if count or address:
                raise ValueError(f"invalid EOF record at line {line_no}")
            eof = True
        elif kind == 4:
            if count != 2 or address:
                raise ValueError(f"invalid extended linear address at line {line_no}")
            upper = int.from_bytes(payload, "big") << 16
        else:
            raise ValueError(f"unsupported record type {kind:02X} at line {line_no}")
    if not eof:
        raise ValueError("missing Intel HEX EOF record")
    size = expected_size if expected_size is not None else (max(data, default=-1) + 1)
    if size < 0 or size > 0x100000000:
        raise ValueError("invalid decoded image size")
    if any(address >= size for address in data):
        raise ValueError("record lies beyond expected image size")
    return bytes(data.get(address, fill) for address in range(size))
