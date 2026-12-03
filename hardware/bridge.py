"""Discrete-phase model of HARDWARE.md; times omit device propagation delays."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Bus:
    address: int = 0
    iorq: bool = False   # True means asserted /IORQ
    m1: bool = False     # True means asserted /M1
    read: bool = False   # True means asserted /RD
    write: bool = False  # True means asserted /WR
    data: int = 0

    @property
    def selected(self):
        return self.iorq and not self.m1 and (self.address & 0xfe) == 0x80 and self.read != self.write

class Bridge:
    def __init__(self, phase=0, fast_cpu=False):
        self.phase = phase
        self.fast_cpu = fast_cpu
        self.transactions = []
        self.reset()
        self.reset_active = False

    @property
    def cpu_clk(self):
        return not bool(self.phase & (1 if self.fast_cpu else 8))

    def reset(self):
        self.state = 'idle'
        self.cs = False
        self.read = False
        self.rs = 0
        self.latch = None
        self.reset_active = True

    def release_reset(self):
        self.reset_active = False

    def wait_asserted(self, bus):
        return not self.reset_active and bus.selected and self.state != 'done'

    def cpu_data(self, bus):
        if not self.reset_active and self.state == 'done' and self.read and bus.selected:
            return self.latch
        return None

    def step(self, bus, acia_data):
        p = self.phase
        self.phase = (p + 1) % 16
        if self.reset_active: return
        if self.state == 'idle' and p == 2 and bus.selected:
            self.rs = bus.address & 1
            self.read = bus.read
            self.cs = True
            self.state = 'service'
        elif self.state == 'service':
            if p == 14 and self.read:
                self.latch = acia_data & 0xff
            elif p == 0:
                self.transactions.append((self.read, self.rs, self.latch if self.read else bus.data & 0xff))
            elif p == 2:
                self.cs = False
                self.state = 'done'
        elif self.state == 'done' and not bus.selected:
            self.state = 'idle'
