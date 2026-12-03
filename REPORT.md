# Překladač, který se přeloží na Z80

Z80 z vlastního zdrojového textu vyrobil dva po sobě jdoucí **bajtově shodné překladače o 4 498 bajtech**. Interpret běžel jako strojový kód Z80 z obrazu ROM. Hostitelský počítač po sestavení ROM posílal přes protokol zdroj a přijímal bajtkód. Pokus proběhl v emulaci Z80 s modelem MC6850. Pro fyzickou desku je připravený obraz ROM, zapojení a krátký sériový test. Logika mostu prošla simulací před syntézou i po ní.

## Proč tento pokus

Chtěl jsem ukázat, kolik stačí dodat zvenčí, aby si malý osmibitový počítač přeložil svůj překladač. Nutný základ je monitor, interpret a jednorázově vytvořený obraz A. A, B i C mají stejný formát a běží nad stejným interpretem. B a C vznikly stejnou cestou jako libovolný program, který člověk pošle po sériové lince.

## Výsledky

| Zkouška | Pozorování |
|---|---|
| Vlastní překlad | A v ROM vyrobil B. B zavedený do RAM vyrobil C. A, B a C mají stejných 4 498 bajtů a SHA-256 `446348fc46ee658b79804f97ea0cc5cd5c056b8712e52887de06a6c73f21ecfc`. |
| Změna významu | Upravený zdroj překladače zvýšil hodnotu každého přeloženého desetinného literálu o jedna. Stejný vstupní program místo `41 0A` (A a LF) vydal `42 0B` (B a VT). Upravený překladač sestavil B na Z80. |
| Rozšíření syntaxe | B vyrobil H se syntaxí `0x`. H opakováním vlastního překladu vyrobil totožný obraz H2 o 4 765 bajtech. Původní překladač hexadecimální demo odmítl bez výstupu, rozšířený je přeložil a demo vydalo `41 0A`. |
| Samostatný program | C přeložil program pro prvočísla do 100 na 228 bajtů. Po zavedení na Z80 vypsal všech 25 prvočísel. Hodnoty souhlasily s nezávislým výpočtem v Pythonu. |

ROM má 32 768 bajtů. Monitor a zásobníkový interpret zabírají prvních 1 042 bajtů, za nimi je A a zbytek obrazu vyplňuje `FFh`. ROM má SHA-256 `3cda8cb66aa5bfb0189f4c693ff9575e4693c02c08cedef51639df57df8df863`.

## Co rozhoduje o rychlosti

Překladač zpracovává 16bitové buňky a při čtení zdroje potřebuje často zjišťovat, zda token odpovídá klíčovému slovu nebo některé dřívější definici. Seskupil jsem kontroly klíčových slov podle délky. Definice pak rozděluji do košů podle prvního znaku a délky. Kolize rozhodne porovnání celého názvu.

Podmínky srovnání jsou stejné pro všechny tři řádky. Každý překladač v ROM překládá tentýž původní zdroj o 8 400 bajtech a vydává tentýž výsledek o 4 789 bajtech. Počítadlo měří emulované T-stavy mezi výzvou monitoru před příkazem a výzvou po jeho dokončení.

| Překladač | Velikost obrazu | T-stavy |
|---|---:|---:|
| Původní | 4 789 B | 2 755 001 193 |
| Klíčová slova podle délky | 4 426 B | 1 684 035 063 |
| Navíc slovník rozdělený do košů | 4 498 B | 1 024 661 952 |

Seskupení klíčových slov a zkrácení vyhledávání ve slovníku ušetřilo **62,81 % T-stavů**. Samotnému interpretu pomohly tabulka skoků, násobení s horní mezí 16 kroků a uchování ukazatele instrukce a zásobníku v registrech IX a IY. V další revizi dostala mez načítání instrukcí vlastní registr a zásobníkové operace pracují přímo na místě. [Obrazy ROM a postup pro srovnání interpretu](bench/comparison/README.md)

Finální překlad B z vlastního zdroje (8 183 bajtů) trval **983 951 569 emulovaných T-stavů**, o 15,6 % méně než u předchozí ROM se shodným překladačem. Při 614,4 kHz to odpovídá přibližně 26 min 41 s práce Z80. Při volitelné frekvenci 4,9152 MHz vychází 3 min 20 s. Samotné bajty tohoto běhu zaberou na lince 9 600 Bd přibližně 26,4 s. T-stavy modelu nezahrnují fyzické čekání na ACIA, přidané stavy WAIT ani latenci USB adaptéru. Celkový čas na desce zůstává k měření.

## Ověření a omezení

- `python -m bench.run --mode emu --source compiler/primes.stack` sestaví ROM, vykoná celý pokus a uloží obrazy, výsledky a sériový záznam do `bench/out/`.
- `python -m compiler.measure_lookup` opakuje srovnání tří překladačů.
- Samostatné testy firmware a překladače ověřují chyby zdrojového textu, meze paměti, zásobníků a délky programu. Diferenciální zkouška porovnává výstup nativní emulace Z80 s malým referenčním interpretem v Pythonu. Most k ACIA má samostatný test všech fází příchodu přístupu.
- Použitý byl Python 3.13, SkoolKit 10.1 a pro nezávislé testy firmware balíček `z80` 1.0.0. Icarus Verilog 13.0 provedl 69 transakcí na každé konfiguraci hodin, a to nad RTL i netlisty ze syntézy pomocí Yosysu 0.63. Testovací zdroj pokrývá obě adresy, oba směry, všech 16 fází zahájení přístupu a reset během transakce. Elektrické měření a běh na osazené desce zůstávají otevřené.

Na začátku nefungovalo pořadí operandů při zápisu do paměti a u dvou zásobníkových operací. Překladač skončil už u první definice, zatímco jednoduchý výstup fungoval. Teprve samostatná kontrola instrukcí VM a její zopakování přes sériovou linku rozdíl odhalily. Druhá potíž byla v sestavení ROM s IX a IY. První průchod assembleru špatně započítal délky instrukcí s indexovými registry, takže adresy skoků neseděly.

Za další hodinu bych na sestavené desce zachytil jeden čtecí a jeden zapisovací cyklus MC6850 a změřil první celý překlad stopkami i logickým analyzátorem. Teprve podle těchto hodnot bych volil mezi rychlejším taktem CPU a šetřením sériových transakcí.
