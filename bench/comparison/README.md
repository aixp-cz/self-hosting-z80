# Srovnání verzí interpretu

Všechny tři ROM obsahují původní překladač. Na stejném normalizovaném zdroji o 8 400 bajtech vytvářejí stejných 4 789 bajtů.

| Obraz ROM | Implementace | T-stavy |
|---|---|---:|
| `linear-dispatch.rom` | Lineární výběr instrukce, násobení opakovaným součtem | 3 868 128 770 |
| `jump-table.rom` | Tabulka skoků a násobení posuny | 3 647 379 946 |
| `indexed-stack.rom` | Navíc ukazatele instrukce a zásobníku v IX a IY | 3 222 431 341 |

Odečet je ze SkoolKit CSimulatoru 10.1 od úvodní výzvy monitoru do návratu k téže výzvě po příkazu `R`. Časování fyzické linky model nepřidává. Z kořene projektu lze měření znovu provést následujícím kódem v Pythonu.

```python
from pathlib import Path

from bench.emulator import EmulatorTransport
from bench.transport import HostLink
from compiler.cross import compile_source

source = Path("compiler/self.stack").read_text(encoding="ascii")
expected = compile_source(source)
names = ("linear-dispatch.rom", "jump-table.rom", "indexed-stack.rom")
for name in names:
    path = Path("bench/comparison") / name
    emulator = EmulatorTransport(path.read_bytes())
    link = HostLink(emulator)
    link.wait_ready()
    before = emulator.tstates
    result, ok = link.run("R", guest_input=source.encode("ascii") + b"\0")
    assert ok and result == expected
    print(path.name, emulator.tstates - before)
```

Novější srovnání používá výchozí košový překladač. `bucketed-original.rom` obsahuje původní interpret s IX a IY. `bench/out/firmware-rom.bin` navíc drží mez načítání v alternativním DE a provádí zásobníkové operace na místě. Oba obrazy překládají stejný soubor `compiler/self_bucketed.stack` na shodných 4 498 bajtů. Stejným způsobem se změřilo 1 166 075 642 a 983 951 569 T-stavů, tedy rozdíl 15,6 %.
