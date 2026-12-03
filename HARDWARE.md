# Deska pro bootstrap na Z80

Cílový stroj je Z84C00, 27C256, 62256 a MC6850. ROM začíná na adrese `0000h`, SRAM na `8000h`. Po resetu ROM inicializuje ACIA a vypíše jediný bajt `52h`. Sériová linka používá 9 600 Bd, 8N1. Následuje referenční zapojení podle katalogových mezí. Funkční zkoušky projektu používají funkční model ACIA v emulátoru, takže elektrické časování desky vyžaduje měření.

### Sběrnice desky

```mermaid
flowchart LR
    CPU["Z84C00"] <-->|"A0–A14, D0–D7"| MEM["27C256 ROM / 62256 SRAM"]
    CPU -->|"A15, /MREQ, /RD, /WR"| DEC["Dekodér paměti"]
    DEC -->|"/CE, /OE, /WE"| MEM
    CPU <-->|"port, /WAIT, D0–D7"| BR["Hodinový most a budiče"]
    BR <-->|"CS0, RS, R/W, E a D0–D7"| ACIA["MC6850"]
    ACIA <-->|"TxD, RxD, GND"| USB["USB–TTL 8N1"]
```

| Obvod | Spoje |
|---|---|
| 27C256 | A0–A14 a D0–D7 přímo na CPU. `/CE = /MREQ OR A15`, `/OE = /RD`. VPP připojte podle katalogového listu konkrétní varianty pro režim čtení. |
| 62256 | A0–A14 a D0–D7 přímo na CPU. `/CE = /MREQ OR NOT A15`, `/OE = /RD`, `/WE = /WR`. |
| Z84C00 | Nastavte `/INT`, `/NMI` a `/BUSREQ` do neaktivní úrovně, `/WAIT` vede z mostu. Resetovací obvod podrží `/RESET` v nule při náběhu +5 V a alespoň tři celé takty po ustálení hodin. |
| MC6850 DIP24 | VSS pin 1, +5 V pin 12. CS1 pin 10 na +5 V, /CS2 pin 9 na GND, CS0 pin 8 z mostu. RS pin 11 a R/W pin 13 z mostu, E pin 14 průběžně z děličky. D0–D7 jsou piny 22 až 15 a vedou na oddělené datové spoje mostu. |
| Sériová strana | /CTS pin 24 a /DCD pin 23 na GND. /IRQ pin 7 a /RTS pin 5 zůstanou nezapojené. RxCLK pin 3 a TxCLK pin 4 dostávají 153,6 kHz. RxD pin 2 na Tx adaptéru, TxD pin 6 na Rx adaptéru, propojit GND. Použijte adaptér s odpovídajícími TTL úrovněmi nebo převodník úrovní pro RS-232. |

Použijte stabilizované +5 V, 100 nF u každého IO a blokovací kondenzátor u napájecího vstupu. Výstupní rozhraní mostu pro čtení MC6850 vyžaduje TTL prahy. Pro oddělení obou datových sběrnic lze použít 74HCT245 ve směru CPU → ACIA a 74HCT574 ve směru ACIA → CPU. Pinout a signály vycházejí z [katalogového listu Motorola MC6850](https://www.theoddys.com/acorn/semiconductor_datasheets/MC6850.pdf) a [příručky Zilog Z80](https://www.zilog.com/docs/z80/um0080.pdf).

## Časování mostu

Port se vybere, když je `/IORQ=0`, `/M1=1`, `A7..A1=1000000` a je aktivní právě jeden z `/RD` a `/WR`. A0 určuje RS. Horní bajt adresy je při přístupu instrukcí `IN A,(n)` nebo `OUT (n),A` obsazen registrem A a dekodér ho ignoruje.

Dělička používá oscilátor 9,8304 MHz a čítač modulo 64. Bit 5 dává 153,6 kHz pro oba sériové hodinové vstupy. Čtyři spodní bity tvoří fáze 0–15. CPU CLK je standardně převrácený bit 3 a E je bit 3. Oba mají 614,4 kHz. Pro čisté hrany použijte registrované hodinové výstupy nebo příslušný bit synchronního čítače. Po inicializaci musí čítač běžet i během resetu CPU.

Volba `FAST_CPU=1` bere hodiny procesoru z převráceného bitu 0 a zvyšuje jejich frekvenci na 4,9152 MHz. Hodiny E a sériové části zůstávají stejné. Pro tuto variantu zvolte rychlostní třídu Z84C00 a paměti s rezervou pro vyšší frekvenci a uzavřete rozpočet zpoždění dekódování, `/WAIT` a budičů pro skutečnou desku.

Most má tři stavy a může být implementován synchronní logikou ve vhodném CPLD nebo v registrech a hradlech. V čekání drží CS0 nízko. Jakmile signály vyberou port, stáhne `/WAIT` bez čekání na fázi 2. Z80 v I/O cyklu vkládá jeden čekací takt sám a další čekání řídí `/WAIT`.

| Okamžik | Akce |
|---|---|
| Fáze 2 ve stavu čekání | Pokud je výběr portu aktivní, nastaví CS0, uloží A0 do RS a nastaví R/W podle směru. Při zápisu zapne budič CPU → ACIA. Přejde do obsluhy. |
| Fáze 8 v obsluze | E stoupne. Vybraný MC6850 při čtení vystaví bajt na své lokální sběrnici. |
| Fáze 14 v obsluze | Při čtení vyvolá jednu vzestupnou hranu na vstupu 74HCT574, který zachytí bajt. |
| Fáze 0 v obsluze | E klesne. Při zápisu MC6850 převezme bajt. |
| Následující fáze 2 v obsluze | Most přejde do stavu hotovo, zruší CS0, při zápisu vypne budič a uvolní `/WAIT`. Při čtení zapne výstup 74HCT574, dokud CPU stále vybírá port. |
| Hotovo | Most ponechá čekání uvolněné. Vrátí se do stavu čekání po skončení výběru portu. |

Při resetu jsou CS0 a výstupní povolení budičů v nule. Reset zároveň maskuje kombinatorní `/WAIT`, aby zůstal uvolněný bez ohledu na stav sběrnice. E je průběžný i mimo přístupy do ACIA. Pro původní MC6850 vychází při 50% střídě E minimum z katalogu s rezervou. Jeden krok trvá 101,7 ns, takže E drží každou úroveň 814 ns. Výběr a směr jsou připravené asi 610 ns před vzestupem E a zůstanou asi 203 ns po jeho sestupu. Čtení zachytí data asi 610 ns po vzestupu oproti katalogovým nejvýše 290 ns. Tyto rozpočty jsou před odečtením zpoždění hradel a rezervy pro konkrétní součástky. Na desce je potřeba ověřit zejména náběh `/WAIT`, okamžik zachycení dat, prodlevu vypnutí budičů a šířku jednotlivých pulzů. [Časové charakteristiky MC6850, tabulka Bus Timing Characteristics](https://www.cpcwiki.eu/imgs/3/3f/MC6850.pdf) · [Časování I/O Z80, obr. 7](https://www.zilog.com/docs/z80/um0080.pdf#page=24)

Firmware zapíše `03h` jako master reset a `15h` pro dělení hodin 16, 8N1, aktivní /RTS, vypnuté IRQ. Proto `153600 / 16 = 9600`. Zápis jde na `80h`, čtení stejného portu vrací stav, `81h` jsou data. Referenční logiku mostu a testovatelný model najdete v [hardware/](hardware/README.md). Po programování ROM lze přejít k postupu v [README](README.md).

## První oživení

1. Porovnejte obsah naprogramované ROM s obrazem v `bench/out/` pomocí čtení v programátoru.
2. Začněte na 614,4 kHz. Po uvolnění resetu děličky ověřte CPU CLK a E kolem 614,4 kHz a oba sériové hodinové vstupy kolem 153,6 kHz. Reset CPU má tyto hodiny nechat běžet.
3. Otevřete sériový test `--task smoke` a resetujte CPU. Na logickém analyzátoru sledujte E, CS0, RS, R/W, `/WAIT` a TxD. První dva zápisy mají RS v nule a data `03h` a `15h`. Po inicializaci má přijít bajt READY `52h`.
4. Při čtení sledujte, že záchytný impuls přijde ještě za vysokého E a že čtecí budič drží data při vzorkování Z80. Při zápisu mají data zůstat platná i po sestupu E. Krátký test provede dva přenosy s úmyslnou chybou mezi nimi.
5. Až krátký test projde, přeložte malý zdroj volbou `--task source` a potom spusťte celý bootstrap. Při přechodu na `FAST_CPU=1` zopakujte měření časování i krátký test.
