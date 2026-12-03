"""Byte transport and protocol driver shared by emulation and serial runs."""
from __future__ import annotations

import time
from typing import Protocol


class ByteTransport(Protocol):
    def read_byte(self, timeout: float = 10.0) -> int: ...
    def write_byte(self, value: int) -> None: ...


class ProtocolError(RuntimeError):
    pass


class HostLink:
    """Implements the monitor's READY / command / requested-byte protocol."""
    READY, NEED_INPUT, OUTPUT, DONE, ERROR = 0x52, 0x05, 0x02, 0x44, 0x45

    def __init__(self, transport: ByteTransport, timeout: float = 10.0):
        self.transport, self.timeout = transport, timeout
        self._ready = False
        self.trace: list[tuple[str, int]] = []
        self.last_status: int | None = None
        self.runs: list[dict] = []

    def _read(self) -> int:
        value = self.transport.read_byte(self.timeout)
        self.trace.append(("target", value))
        return value

    def _write(self, value: int) -> None:
        value &= 255
        self.trace.append(("host", value))
        self.transport.write_byte(value)

    def wait_ready(self) -> None:
        if not self._ready:
            if self._read() != self.READY:
                raise ProtocolError("monitor did not send READY (52)")
            self._ready = True

    def run(self, command: str, image: bytes = b"", guest_input: bytes = b"", label: str | None = None) -> tuple[bytes, bool]:
        if command not in ("R", "L"):
            raise ValueError("command must be R or L")
        if command == "L" and not (1 <= len(image) <= 8192):
            raise ValueError("RAM image must contain 1..8192 bytes")
        self.wait_ready()
        trace_start = len(self.trace)
        tstate_start = getattr(self.transport, "tstates", None)
        self._write(ord(command))
        self._ready = False
        queued = bytearray(((len(image).to_bytes(2, "little") + image) if command == "L" else b"") + guest_input)
        queued_pos = 0
        output = bytearray()
        while True:
            token = self._read()
            if token == self.NEED_INPUT:
                self._ready = False
                if queued_pos < len(queued):
                    self._write(queued[queued_pos]); queued_pos += 1
                else:
                    raise ProtocolError("target requested more input than supplied")
            elif token == self.OUTPUT:
                self._ready = False
                output.append(self._read())
            elif token in (self.DONE, self.ERROR):
                self.last_status = token
                self._ready = False
                if queued_pos < len(queued) and token == self.DONE:
                    raise ProtocolError("target finished before consuming all supplied bytes")
                if self._read() != self.READY:
                    raise ProtocolError("completion was not followed by READY")
                self._ready = True
                trace_delta = self.trace[trace_start:]
                tstate_end = getattr(self.transport, "tstates", None)
                self.runs.append({
                    "label": label or f"{command}-{len(self.runs) + 1}",
                    "command": command,
                    "status": "done" if token == self.DONE else "error",
                    "output_bytes": len(output),
                    "host_wire_bytes": sum(direction == "host" for direction, _ in trace_delta),
                    "target_wire_bytes": sum(direction == "target" for direction, _ in trace_delta),
                    "tstates": (tstate_end - tstate_start) if tstate_start is not None else None,
                })
                return bytes(output), token == self.DONE
            else:
                raise ProtocolError(f"unexpected target byte {token:02x}")


class SerialTransport:
    """Lazy pyserial adapter; only opens hardware when explicitly requested."""
    def __init__(self, port: str, baudrate: int = 9600):
        try:
            import serial  # type: ignore
        except ImportError as exc:
            raise RuntimeError("physical serial requires pyserial (install it separately)") from exc
        self._serial = serial.Serial(port, baudrate=baudrate, timeout=0.05, write_timeout=2)

    def read_byte(self, timeout: float = 10.0) -> int:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            b = self._serial.read(1)
            if b:
                return b[0]
        raise TimeoutError("serial byte timeout")

    def write_byte(self, value: int) -> None:
        self._serial.write(bytes((value & 255,)))

    def close(self) -> None:
        self._serial.close()
