"""Compare three compiler variants on identical inputs and native firmware."""
from pathlib import Path
import hashlib
import importlib.metadata
from compiler.cross import compile_source
from firmware.build import build_rom
from bench.emulator import EmulatorTransport
from bench.transport import HostLink

def main():
    root = Path(__file__).parent
    # Normalize line endings for reproducible measurements on Windows and Unix.
    workload = (root / 'self.stack').read_text(encoding='ascii').encode('ascii')
    expected = compile_source(workload.decode('ascii'))
    firmware = Path('firmware/monitor.asm').read_text(encoding='ascii').encode('ascii')
    print('native Z80 emulator SkoolKit CSimulator', importlib.metadata.version('skoolkit'),
          'normalized monitor source SHA256', hashlib.sha256(firmware).hexdigest(), flush=True)
    print('ROM seed compiles identical', len(workload), 'source bytes via serial protocol;',
          'includes input/output framing and guest work, excludes ROM boot and RAM load', flush=True)
    print('exact emulated T-states; 614400 Hz nominal board clock; not physical timing', flush=True)
    for name in ('self.stack', 'self_length_grouped.stack', 'self_bucketed.stack'):
        seed = compile_source((root / name).read_text(encoding='ascii'))
        rom = build_rom(seed)
        em = EmulatorTransport(rom); link = HostLink(em, timeout=120)
        link.wait_ready(); before = em.tstates
        actual, done = link.run('R', guest_input=workload + b'\0')
        assert done and actual == expected
        print(name, len(seed), em.tstates-before, 'ROM SHA256', hashlib.sha256(rom).hexdigest(), flush=True)

if __name__ == '__main__': main()
