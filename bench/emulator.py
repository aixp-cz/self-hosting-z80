"""SkoolKit Z80 emulator transport with exact T-state accounting."""
from __future__ import annotations

from collections import deque
from .transport import ByteTransport


class EmulatorTransport(ByteTransport):
    """Run the ROM on SkoolKit's native CSimulator and model a polled 6850."""

    DEFAULT_TSTATE_LIMIT = 25_000_000

    def __init__(self, rom: bytes, tstate_limit: int = DEFAULT_TSTATE_LIMIT):
        if len(rom) != 0x8000:
            raise ValueError("ROM must be exactly 32768 bytes")
        try:
            from skoolkit import CSimulator
        except ImportError as exc:
            raise RuntimeError("emulation requires the installed SkoolKit CSimulator") from exc
        self.memory = bytearray(0x10000)
        self.memory[:len(rom)] = rom
        self._rom = bytes(rom)
        # All monitor transmissions pass through TX's OUT (129),A. Stop just
        # after that instruction, at a real instruction boundary, for each byte.
        out_addr = rom.find(bytes((0xD3, 0x81)))
        if out_addr < 0:
            raise ValueError("ROM does not contain OUT (129),A serial transmit")
        self._stop_pc = out_addr + 2
        self.cpu = CSimulator(self.memory)
        # CSimulator owns a separate bytearray; inspect that live copy when
        # enforcing the ROM write-protection invariant.
        self.memory = self.cpu.memory
        self._rx: deque[int] = deque()
        self._tx: deque[int] = deque()
        self.input_values: list[int] = []
        self.output_values: list[int] = []
        self.error_marker_pc: int | None = None
        self._control = 0
        self.border = 0
        self._tstate_limit = tstate_limit
        self._tstates = int(self.cpu.registers[25])
        self.cpu.set_tracer(self)

    @property
    def tstates(self) -> int:
        return int(self.cpu.registers[25]) - self._tstates

    def read_port(self, registers, address: int) -> int:
        port = address & 255
        if port == 0x80:
            return (1 if self._rx else 0) | 2
        if port == 0x81:
            value = self._rx.popleft() if self._rx else 0
            self.input_values.append(value)
            return value
        return 0

    def write_port(self, registers, address: int, value: int, _tstates: int = 0) -> None:
        port = address & 255
        value &= 255
        if port == 0x80:
            self._control = 0 if value == 0x03 else value
        elif port == 0x81:
            self._tx.append(value)
            self.output_values.append(value)
            if value == 0x45:
                self.error_marker_pc = int(registers[24])

    def _check_rom(self) -> None:
        if self.memory[:0x8000] != self._rom:
            raise RuntimeError("Z80 wrote to the protected ROM region")

    def read_byte(self, timeout: float = 10.0) -> int:
        # CSimulator.trace bounds even nonreturning guests while stopping exactly
        # at the TX continuation address. ACIA polling pauses for host handling.
        if not self._tx:
            start_pc = int(self.cpu.registers[24])
            tstate_limit = int(self.cpu.registers[25]) + self._tstate_limit
            stop_reason, _operations = self.cpu.trace(
                start_pc, self._stop_pc, 0, tstate_limit, False,
                None, None, None, None, None)
            self._check_rom()
            if stop_reason == 2:
                raise TimeoutError("emulated target did not transmit within its T-state budget")
            if stop_reason != 3:
                raise RuntimeError(f"unexpected CSimulator stop condition {stop_reason}")
        if not self._tx:
            raise TimeoutError(f"emulated target reached serial stop PC {self._stop_pc:04x} without TX")
        return self._tx.popleft()

    def write_byte(self, value: int) -> None:
        self._rx.append(value & 255)
