"""Run the ROM bootstrap proof or focused serial/emulator bring-up tasks."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

from .emulator import EmulatorTransport
from .ihex import decode_ihex, encode_ihex
from .transport import HostLink, SerialTransport

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = Path(__file__).resolve().parent / "out"
OUT = DEFAULT_OUT


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_source(path: Path) -> bytes:
    return path.read_text(encoding="ascii").encode("ascii")


def capture(name: str, data: bytes, evidence: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{name}.bin").write_bytes(data)
    evidence[name] = {"bytes": len(data), "sha256": sha(data)}


def successful(link: HostLink, cmd: str, image=b"", source=b"", label: str | None = None) -> bytes:
    out, ok = link.run(cmd, image=image, guest_input=source, label=label)
    if not ok:
        detail = ""
        if isinstance(link.transport, EmulatorTransport):
            detail = (f"; error-marker PC={link.transport.error_marker_pc!r}, T-states={link.transport.tstates}, "
                      f"input bytes read={len(link.transport.input_values)}")
        raise RuntimeError(f"target signaled ERROR during {cmd} run after {len(out)} output bytes{detail}")
    return out


def read_guest_source(path: Path) -> bytes:
    data = path.read_bytes()
    try:
        data.decode("ascii")
    except UnicodeDecodeError as exc:
        raise ValueError(f"source must be ASCII: {exc}") from exc
    if b"\0" in data:
        raise ValueError("source must not contain NUL; runner appends the terminator")
    return data


def run_smoke(link: HostLink, evidence: dict) -> None:
    """Check protocol markers, byte echo, trap status, and monitor recovery."""
    echo_image = bytes((21, 22, 21, 22, 0))  # GET, PUT twice, root RET
    capture("smoke-echo-program", echo_image, evidence)
    first = successful(link, "L", echo_image, b"\x05\x52", label="smoke-echo")
    capture("smoke-echo-output", first, evidence)
    if first != b"\x05\x52":
        raise RuntimeError(f"hand-coded echo expected marker bytes 05 52, got {first!r}")

    invalid_image = bytes((0xFF,))
    capture("smoke-invalid-program", invalid_image, evidence)
    invalid_output, invalid_ok = link.run("L", invalid_image, label="smoke-trap-recovery")
    capture("smoke-invalid-output", invalid_output, evidence)
    if invalid_ok or link.last_status != HostLink.ERROR:
        raise RuntimeError("invalid bytecode did not return monitor ERROR (45)")
    if invalid_output:
        raise RuntimeError(f"invalid bytecode emitted unexpected payload before ERROR: {invalid_output.hex()}")

    second = successful(link, "L", echo_image, b"\x05\x52", label="smoke-recovery-echo")
    capture("smoke-recovery-output", second, evidence)
    if second != b"\x05\x52":
        raise RuntimeError(f"monitor did not recover after trap: expected marker bytes 05 52, got {second!r}")

    target_bytes = [value for direction, value in link.trace if direction == "target"]
    markers = {f"{v:02X}": target_bytes.count(v) for v in (0x52, 0x05, 0x02, 0x44, 0x45)}
    evidence["checks"]["smoke_markers"] = markers
    evidence["checks"]["smoke_run_statuses"] = [run["status"] for run in link.runs]
    if not all(markers[f"{v:02X}"] for v in (0x52, 0x05, 0x02, 0x44, 0x45)):
        raise RuntimeError(f"smoke did not observe all protocol markers: {markers}")
    if [run["status"] for run in link.runs] != ["done", "error", "done"]:
        raise RuntimeError("smoke command sequence did not recover to a successful run")
    evidence["checks"]["smoke_echo_and_recovery"] = True


def run_source(link: HostLink, evidence: dict, source_path: Path, runtime_input: bytes = b"") -> None:
    """Compile an ASCII source with the ROM seed and execute its emitted image."""
    source = read_guest_source(source_path)
    capture("source-input", source, evidence)
    image, ok = link.run("R", guest_input=source + b"\0", label=f"ROM-compiles-{source_path.name}")
    capture("source-bytecode", image, evidence)
    evidence["checks"]["source_compile_status"] = "done" if ok else "error"
    if not ok:
        raise RuntimeError(f"ROM compiler rejected source {source_path}")
    if runtime_input:
        capture("source-runtime-input", runtime_input, evidence)
    output = successful(link, "L", image, source=runtime_input, label=f"run-{source_path.name}")
    capture("source-output", output, evidence)
    evidence["checks"]["source_run"] = True


def run_bootstrap(link: HostLink, evidence: dict, self_src: bytes, hex_src: bytes,
                  seed: bytes | None, source_path: Path | None) -> None:
    smoke = successful(link, "L", bytes((1, 0x41, 0, 22, 0)), label="hand-vm-smoke")
    if smoke != b"A":
        raise RuntimeError(f"hand-coded VM smoke expected A, got {smoke!r}")
    evidence["checks"]["hand_vm_load_output_done"] = True

    demo_src = canonical_source(ROOT / "compiler" / "demo.stack")
    b_image = successful(link, "R", source=self_src + b"\0", label="ROM-A-compiles-self-to-B")
    capture("B", b_image, evidence)
    c_image = successful(link, "L", b_image, self_src + b"\0", label="B-recompiles-self-to-C")
    capture("C", c_image, evidence)
    evidence["checks"]["A_equals_B"] = (b_image == seed) if seed is not None else None
    evidence["checks"]["B_equals_C"] = (b_image == c_image)
    if seed is not None and b_image != seed:
        raise RuntimeError("seed A and ROM-produced B differ byte-for-byte")
    if b_image != c_image:
        raise RuntimeError("B and C differ byte-for-byte")

    demo_bin = successful(link, "L", b_image, demo_src + b"\0", label="B-compiles-demo")
    capture("stock-demo-bytecode", demo_bin, evidence)
    stock_output = successful(link, "L", demo_bin, label="stock-demo-execution")
    capture("stock-demo-output", stock_output, evidence)
    if stock_output != b"A\n":
        raise RuntimeError(f"stock demo output expected A+LF, got {stock_output!r}")

    old, new = b"1 emit num @ word", b"1 emit num @ 1 + word"
    if self_src.count(old) != 1:
        raise RuntimeError("mutation anchor must occur exactly once in the selected compiler source")
    altered_src = self_src.replace(old, new)
    (OUT / "mutated-self.stack").write_bytes(altered_src)
    mutated_image = successful(link, "L", b_image, altered_src + b"\0", label="B-builds-mutated-compiler")
    capture("mutated-compiler", mutated_image, evidence)
    altered_demo = successful(link, "L", mutated_image, demo_src + b"\0", label="mutant-compiles-demo")
    capture("mutated-demo-bytecode", altered_demo, evidence)
    altered_output = successful(link, "L", altered_demo, label="mutated-demo-execution")
    capture("mutated-demo-output", altered_output, evidence)
    if altered_output != b"B\v":
        raise RuntimeError(f"mutated demo output expected B+VT, got {altered_output!r}")
    evidence["checks"].update({
        "demo_behavior_changed": stock_output != altered_output,
        "stock_demo_output_hex": stock_output.hex(),
        "mutated_demo_output_hex": altered_output.hex(),
    })

    hex_demo = canonical_source(ROOT / "compiler" / "hex_demo.stack")
    h_image = successful(link, "L", b_image, hex_src + b"\0", label="B-builds-hex-compiler")
    capture("hex-compiler", h_image, evidence)
    h2 = successful(link, "L", h_image, hex_src + b"\0", label="H-rebuilds-H2")
    capture("hex-compiler-rebuilt", h2, evidence)
    if h_image != h2:
        raise RuntimeError("hexadecimal compiler H and rebuilt H2 differ")
    evidence["checks"]["H_equals_H2"] = True
    partial, stock_hex_ok = link.run("L", b_image, guest_input=hex_demo + b"\0", label="B-rejects-hex-demo")
    if stock_hex_ok or partial:
        raise RuntimeError(f"stock compiler must reject hex demo without output (ok={stock_hex_ok}, bytes={partial.hex()})")
    capture("stock-hex-demo-partial", partial, evidence)
    hex_demo_image = successful(link, "L", h_image, hex_demo + b"\0", label="H-compiles-hex-demo")
    capture("hex-demo-bytecode", hex_demo_image, evidence)
    hex_output = successful(link, "L", hex_demo_image, label="hex-demo-execution")
    capture("hex-demo-output", hex_output, evidence)
    if hex_output != b"A\n":
        raise RuntimeError(f"hex demo output expected A+LF, got {hex_output!r}")
    evidence["checks"]["hex_demo_output"] = hex_output.hex()

    if source_path:
        run_source(link, evidence, source_path)


def save_run_evidence(evidence: dict, link: HostLink, transport, mode: str) -> None:
    evidence["protocol_runs"] = link.runs
    for stage in link.runs:
        if stage["tstates"] is not None:
            stage["cpu_seconds_default_614400_hz"] = stage["tstates"] / 614_400
            stage["cpu_seconds_fast_4915200_hz"] = stage["tstates"] / 4_915_200
    host_bytes = sum(direction == "host" for direction, _ in link.trace)
    target_bytes = sum(direction == "target" for direction, _ in link.trace)
    evidence["wire"] = {
        "host_to_target_bytes": host_bytes,
        "target_to_host_bytes": target_bytes,
        "total_bytes": host_bytes + target_bytes,
        "ideal_sequential_seconds_at_9600_8n1": (host_bytes + target_bytes) * 10 / 9600,
        "timing_note": "Counts every direction sequentially at 10 bits per byte; full-duplex transfer can overlap some host and target bytes.",
    }
    if mode == "emu":
        evidence["tstates"] = transport.tstates
        evidence["tstate_precision"] = "exact instruction T-states from SkoolKit CSimulator register 25; host wait time and real board clock are excluded"
        evidence["cpu_seconds_default_614400_hz"] = transport.tstates / 614_400
        evidence["cpu_seconds_fast_4915200_hz"] = transport.tstates / 4_915_200
    else:
        evidence["tstate_precision"] = "not measured by host serial runner"
        evidence["physical_execution"] = bool(link.runs)


def main(argv=None) -> int:
    global OUT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", choices=("bootstrap", "smoke", "source"), default="bootstrap",
                        help="bootstrap runs the full proof; smoke checks echo/trap recovery; source compiles and runs --source")
    parser.add_argument("--mode", choices=("emu", "serial"), default="emu")
    parser.add_argument("--port", help="serial port, e.g. COM4 (serial mode only)")
    parser.add_argument("--baud", type=int, default=9600)
    parser.add_argument("--rom", type=Path, help="prebuilt 32768-byte ROM image (required in serial mode; optional for focused emulation tasks)")
    parser.add_argument("--compiler-source", type=Path, default=Path("compiler/self_bucketed.stack"), help="seed source for an emulated ROM and bootstrap input")
    parser.add_argument("--hex-source", type=Path, default=Path("compiler/hex_bucketed.stack"), help="hexadecimal compiler source for bootstrap")
    parser.add_argument("--source", type=Path, help="source-only input, or an extra compile/run after the default bootstrap proof")
    parser.add_argument("--input", type=Path, help="raw guest bytes supplied on GET requests; valid only with --task source")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="artifact root; focused tasks use an additional smoke/ or source/ subdirectory")
    args = parser.parse_args(argv)

    if args.task == "source" and not args.source:
        parser.error("--task source requires --source")
    if args.task == "smoke" and args.source:
        parser.error("--task smoke cannot be combined with --source")
    if args.input and args.task != "source":
        parser.error("--input is valid only with --task source")
    if args.mode == "serial" and (not args.port or not args.rom):
        parser.error("--mode serial requires both --port and --rom")
    if args.mode == "emu" and args.port:
        parser.error("--port is valid only with --mode serial")
    if args.mode == "emu" and args.rom and args.task == "bootstrap":
        parser.error("--mode emu --rom is supported only with --task smoke or source; bootstrap builds A into ROM")
    if args.mode == "emu" and args.rom and args.task not in ("smoke", "source"):
        parser.error("prebuilt --rom is supported only for smoke/source tasks")

    out_root = args.out if args.task == "bootstrap" else args.out / args.task
    OUT = out_root
    OUT.mkdir(parents=True, exist_ok=True)
    source_path = args.source
    if source_path and not source_path.is_absolute():
        source_path = ROOT / source_path
    if args.task == "source" or (args.task == "bootstrap" and source_path):
        assert source_path is not None
        read_guest_source(source_path)  # Fail before opening a physical port.
    runtime_input = args.input.read_bytes() if args.input else b""

    compiler_path = args.compiler_source if args.compiler_source.is_absolute() else ROOT / args.compiler_source
    hex_path = args.hex_source if args.hex_source.is_absolute() else ROOT / args.hex_source
    self_src = canonical_source(compiler_path) if args.task == "bootstrap" else b""
    hex_src = canonical_source(hex_path) if args.task == "bootstrap" else b""
    seed = None
    if args.mode == "serial":
        rom = args.rom.read_bytes()
        if len(rom) != 32768:
            parser.error("--rom must be exactly 32768 bytes")
        transport = SerialTransport(args.port, args.baud)
        print(f"Serial port {args.port} opened at {args.baud} baud; reset or power on the board now.", flush=True)
    elif args.rom:
        rom = args.rom.read_bytes()
        if len(rom) != 32768:
            parser.error("--rom must be exactly 32768 bytes")
        transport = EmulatorTransport(rom)
    else:
        from compiler.cross import compile_source
        from firmware.build import build_rom
        seed_src = canonical_source(compiler_path)
        seed = compile_source(seed_src.decode("ascii"))
        rom = build_rom(seed)
        transport = EmulatorTransport(rom)

    evidence: dict = {
        "task": args.task,
        "mode": args.mode,
        "rom": {"bytes": len(rom), "sha256": sha(rom)},
        "checks": {},
        "physical_execution": False,
    }
    if args.mode == "serial":
        evidence["rom_hash_scope"] = "SHA-256 is for the supplied ROM file; the runner does not read back or verify EPROM contents."
    if args.task == "bootstrap":
        evidence["compiler_source"] = str(compiler_path.relative_to(ROOT)) if compiler_path.is_relative_to(ROOT) else str(compiler_path)
        evidence["hex_source"] = str(hex_path.relative_to(ROOT)) if hex_path.is_relative_to(ROOT) else str(hex_path)
    capture("firmware-rom", rom, evidence)
    ihex = encode_ihex(rom)
    if decode_ihex(ihex, expected_size=32768, fill=0xFF) != rom:
        raise RuntimeError("Intel HEX round-trip does not match the ROM bytes")
    ihex_bytes = ihex.encode("ascii")
    (OUT / "firmware-rom.hex").write_bytes(ihex_bytes)
    evidence["firmware-rom-hex"] = {"data_bytes": len(rom), "file_bytes": len(ihex_bytes), "sha256": sha(ihex_bytes), "roundtrip_verified": True}
    if seed is not None:
        capture("A", seed, evidence)

    link = HostLink(transport, timeout=30.0 if args.mode == "serial" else 10.0)
    try:
        if args.task == "smoke":
            run_smoke(link, evidence)
        elif args.task == "source":
            assert source_path is not None
            run_source(link, evidence, source_path, runtime_input)
        else:
            run_bootstrap(link, evidence, self_src, hex_src, seed, source_path)
    finally:
        save_run_evidence(evidence, link, transport, args.mode)
        (OUT / "evidence.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
        (OUT / "protocol-trace.jsonl").write_text(
            "".join(json.dumps({"direction": direction, "byte": f"{value:02x}"}) + "\n"
                   for direction, value in link.trace), encoding="utf-8")
        if hasattr(transport, "close"):
            transport.close()
    print(json.dumps(evidence, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"bench: {exc}", file=sys.stderr)
        raise SystemExit(1)
