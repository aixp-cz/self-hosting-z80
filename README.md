# Překladač, který se přeloží na Z80

Malý zásobníkový jazyk stačí k napsání vlastního překladače. V tomto pokusu překladač v ROM načte přes 6850 vlastní zdroj a vyšle obraz B. Z80 pak zavede B do RAM a překladem téhož zdroje vyrobí C. Hostitelský počítač obě vydání přijímá a porovnává. Výsledkem překladu je přenosný bajtkód pro interpret v ROM.

### Co běží kde

```mermaid
sequenceDiagram
    participant H as Hostitel
    participant R as Z80 · ROM
    participant M as Z80 · RAM
    H->>R: Před spuštěním vytvoří ROM s překladačem A
    H->>R: Zdroj překladače
    R-->>H: A vydá obraz B
    H->>M: Zavede B a pošle tentýž zdroj
    M-->>H: B vydá obraz C
    H->>H: Porovná B a C bajt po bajtu
```

## Spuštění na emulátoru

Vyžaduje Python 3 a SkoolKit s nativním jádrem CSimulator. SkoolKit sestaví ROM a při zkoušce vykonává instrukce Z80. Samostatné testy firmware používají také balíček `z80`. Ověřené verze uvádí [REPORT.md](REPORT.md). Příkaz spusťte z kořene projektu.

```text
python -m bench.run --mode emu
```

V `bench/out/` vznikne 32KiB obraz ROM v binárním formátu i Intel HEX, jednotlivé generace překladače, bajtkód a výstupy demonstračních programů a protokol `evidence.json` s kontrolami a SHA-256. Formát bajtkódu a sériového protokolu popisuje [ARCHITECTURE.md](ARCHITECTURE.md). Syntaxe, omezení a krátké příklady jsou v [compiler/README.md](compiler/README.md).

Parametr `--source compiler/primes.stack` přidá překlad a spuštění programu, který vypíše prvočísla do 100. Výstup bude v `bench/out/source-output.bin`.

Pro rychlou kontrolu monitoru nebo samostatné spuštění programu použijte:

```text
python -m bench.run --task smoke
python -m bench.run --task source --source compiler/primes.stack
```

První příkaz ověří přenos bajtů do Z80 a zpět a zotavení monitoru po chybě programu. Druhý přeloží a spustí zvolený zdroj. Pro program, který čte přes `get`, můžete přidat `--input soubor.bin`. Bajty se předávají programu v původní podobě. Výsledky jsou v `bench/out/smoke/` a `bench/out/source/`.

## Spuštění na desce

Zapojení, paměťovou mapu a časování MC6850 popisuje [HARDWARE.md](HARDWARE.md). Naprogramujte `bench/out/firmware-rom.bin` nebo `bench/out/firmware-rom.hex` do ROM od adresy `0000h`. Připojte sériový adaptér a použijte Python s balíčkem `pyserial`. Nahraďte `COMx` jménem portu. Desku resetujte po otevření portu, aby test přijal úvodní bajt `52h`.

```text
python -m bench.run --mode serial --port COMx --rom bench/out/firmware-rom.bin --out bench/serial-out --task smoke
```

Celý pokus na desce spustíte volbou `--task bootstrap`. Emulace a deska používají shodné příkazy a rámce. Host čeká na výzvu před každým odeslaným bajtem, takže protokol obslouží i ACIA bez přijímací FIFO. SHA-256 v sériovém protokolu popisuje soubor ROM zadaný hostiteli. Obsah osazeného čipu ověřte v programátoru.
