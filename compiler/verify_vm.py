"""Optional differential check against the actual native Z80 ROM via ACIA.

Requires the optional third-party z80 emulator. The reference VM is only used
for successful programs; trapping cases have explicit expectations.
"""
from pathlib import Path
from compiler.cross import compile_source
from compiler.refvm import run
from firmware.build import build_rom
from bench.emulator import EmulatorTransport
from bench.transport import HostLink

def main():
    rom = build_rom(compile_source(Path('compiler/self.stack').read_text(encoding='ascii')))
    link = HostLink(EmulatorTransport(rom), timeout=30)
    cases = {
        'stack order': ': main 17 42 swap put put 17 42 over put put put ;',
        'subtraction': ': main 3 5 - put 5 3 - put ;',
        'comparison': ': main 1 2 < put 2 1 < put 65535 0 < put 0 65535 < put ;',
        'multiply': ': main 257 255 * 256 255 * - put ;',
        'logic': ': main 165 60 and put 165 60 or put 165 60 xor put 32 32 = put ;',
        'byte boundary': ': main 234 16383 c! 16383 c@ put ;',
        'word boundary': ': main 4660 16382 ! 16382 @ put 16383 c@ put ;',
        'loops and calls': ': twice dup + ; : main 3 begin dup while dup twice put 1 - repeat drop ;',
        'zeroed memory': ': main 10 c@ put 16382 @ put ;',
    }
    for name, source in cases.items():
        code = compile_source(source)
        expected = run(code, b'')
        actual, done = link.run('L', code)
        assert done and actual == expected, (name, expected.hex(), actual.hex(), done)
        print(name, actual.hex())

    bad = {
        'byte address beyond guest': ': main 16384 c@ ;',
        'word read crosses guest': ': main 16383 @ ;',
        'word write crosses guest': ': main 1 16383 ! ;',
        'stack underflow': ': main drop ;',
        'stack overflow': ': main ' + '1 ' * 1025 + ';',
        'return stack overflow': ': recurse recurse ; : main recurse ;',
    }
    for name, source in bad.items():
        out, done = link.run('L', compile_source(source))
        assert not done and not out, (name, out.hex(), done)
        print(name, 'trapped')

    largest_stack = compile_source(': main ' + '1 ' * 1024 + 'drop ' * 1024 + ';')
    out, done = link.run('L', largest_stack)
    assert done and not out
    print('1024-cell stack capacity accepted')

    echo = compile_source(': main get put get put ;')
    out, done = link.run('L', echo, guest_input=b'\x00\xff')
    assert done and out == b'\x00\xff'
    print('guest input/output NUL and FF:', out.hex())
    for name, code in {
        'truncated literal': bytes([1, 0]),
        'jump out of image': bytes([2, 3, 0]),
        'truncated jump': bytes([2, 0]),
        'unknown opcode': bytes([24]),
    }.items():
        out, done = link.run('L', code)
        assert not done and not out, (name, out.hex(), done)
        print(name, 'trapped')

    src = Path('compiler/demo.stack').read_bytes()
    actual, done = link.run('R', guest_input=src + b'\0')
    assert done and actual == compile_source(src.decode('ascii'))
    print('ROM seed compiles demo:', len(actual), 'bytes')


if __name__ == "__main__":
    main()
