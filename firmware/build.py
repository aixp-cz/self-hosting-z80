"""Reproducible two-pass assembler for the firmware's small SkoolKit source."""
from __future__ import annotations

import re
from pathlib import Path

from skoolkit.z80 import Assembler

SOURCE = Path(__file__).with_name("monitor.asm")
ROM_SIZE = 0x8000


def _assemble_source(source: str) -> bytes:
    parsed = []
    for raw in source.splitlines():
        line = raw.split(";", 1)[0].strip()
        if not line:
            continue
        label = None
        if ":" in line:
            label, line = line.split(":", 1)
            label, line = label.strip(), line.strip()
        parts = line.split(None, 1)
        if len(parts) == 2 and parts[1].upper().startswith("EQU "):
            parsed.append((label or parts[0], "EQU", parts[1][4:].strip()))
        else:
            parsed.append((label, parts[0].upper() if parts else "", parts[1] if len(parts) > 1 else ""))

    symbols: dict[str, int] = {}
    lines = []
    # Forward references need one discovery pass; two further passes settle
    # expressions such as seed_end-seed after all labels are known.
    for _ in range(4):
        pc = 0
        lines = []
        discovered = {}
        for label, op, arg in parsed:
            if op == "EQU":
                try:
                    discovered[label] = _expr(arg, symbols)
                except ValueError:
                    discovered[label] = 0
                continue
            if label:
                discovered[label] = pc
            if op == "ORG":
                pc = _expr(arg, symbols)
                continue
            if not op:
                continue
            lines.append((pc, op, arg))
            if op == "DEFB":
                pc += len(_split_csv(arg))
            elif op == "DEFW":
                pc += 2 * len(_split_csv(arg))
            elif op == "DEFS":
                try:
                    pc += _expr(arg.split(",", 1)[0], symbols)
                except ValueError:
                    pass
            else:
                known = {**symbols, **discovered}
                safe_arg = _replace_symbols(arg, known)
                safe_arg = re.sub(r"\b[A-Za-z_][A-Za-z_0-9]*\b", lambda m: "0" if m.group(0).upper() not in {"A", "B", "C", "D", "E", "H", "L", "AF", "BC", "DE", "HL", "IX", "IY", "SP", "NZ", "Z", "NC", "PO", "PE", "P", "M", "I", "R"} else m.group(0), safe_arg)
                statement = op + (" " + safe_arg if safe_arg else "")
                pc += len(Assembler().assemble(statement, pc))
        symbols = discovered

    image = bytearray([0xFF]) * ROM_SIZE
    asm = Assembler()
    for address, op, arg in lines:
        if not op:
            continue
        if op in ("DEFB", "DEFW"):
            width = 1 if op == "DEFB" else 2
            data = []
            for item in _split_csv(arg):
                value = _expr(item, symbols)
                data.extend([value & 255] if width == 1 else [value & 255, (value >> 8) & 255])
        elif op == "DEFS":
            count, *rest = _split_csv(arg)
            data = [(_expr(rest[0], symbols) if rest else 0xFF)] * _expr(count, symbols)
        else:
            statement = op + (" " + arg if arg else "")
            statement = _replace_symbols(statement, symbols)
            data = list(asm.assemble(statement, address))
            if not data:
                raise ValueError(f"SkoolKit could not assemble {address:04X}: {statement}")
        if address < 0 or address + len(data) > ROM_SIZE:
            raise ValueError(f"ROM overflow at {address:04X}")
        image[address:address + len(data)] = bytes(data)
    return bytes(image)


def _split_csv(s: str) -> list[str]:
    return [part.strip() for part in s.split(",") if part.strip()]


def _replace_symbols(statement: str, symbols: dict[str, int]) -> str:
    for name in sorted(symbols, key=len, reverse=True):
        statement = re.sub(rf"\b{re.escape(name)}\b", str(symbols[name]), statement)
    return statement


def _expr(expression: str, symbols: dict[str, int]) -> int:
    expression = _replace_symbols(expression.strip(), symbols)
    if not re.fullmatch(r"[0-9+*() \-]+", expression):
        raise ValueError(f"Invalid assembly expression: {expression}")
    return int(eval(expression, {"__builtins__": {}}, {}))


def build_rom(seed: bytes) -> bytes:
    """Build a 32 KiB ROM image, inserting the supplied seed at ``seed``."""
    if not isinstance(seed, bytes) or not seed:
        raise ValueError("seed must be a non-empty bytes object")
    source = SOURCE.read_text(encoding="ascii")
    marker = "        DEFB 0\nseed_end:"
    source = source.replace(marker, "        DEFB " + ",".join(map(str, seed)) + "\nseed_end:")
    if marker not in SOURCE.read_text(encoding="ascii"):
        raise ValueError("seed marker missing")
    return _assemble_source(source)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--seed", type=Path)
    args = parser.parse_args()
    image = build_rom(args.seed.read_bytes() if args.seed else b"\x00")
    args.output.write_bytes(image)
    print(f"wrote {len(image)} bytes to {args.output}")
