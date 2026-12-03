"""Optional workspace-local YoWASP synthesis runner for the two RTL configurations."""
import sys
import uuid
from pathlib import Path
import yowasp_runtime
import yowasp_yosys


def make_wasi_temp(*, prefix):
    # Windows TemporaryDirectory ACLs may block WASI; use an ordinary workspace dir.
    directory = Path('hardware/out') / (prefix + uuid.uuid4().hex)
    directory.mkdir(parents=True, exist_ok=False)
    return str(directory.resolve())


def main():
    mode = int(sys.argv[1])
    if mode not in (0, 1): raise ValueError('mode must be 0 or 1')
    yowasp_runtime.tempfile.mkdtemp = make_wasi_temp
    script = (f'read_verilog hardware/acia_bridge.v; chparam -set FAST_CPU {mode} acia_bridge; '
              f'synth -top acia_bridge -noabc; check -assert; '
              f'write_verilog -noattr hardware/out/gate_{mode}.v')
    return yowasp_yosys.run_yosys(['-Q', '-T', '-p', script])


if __name__ == '__main__': sys.exit(main())
