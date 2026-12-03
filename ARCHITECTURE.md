# Z80 bootstrap

The ROM contains a monitor, a bytecode interpreter written in native Z80 assembly and a seed compiler (A), already encoded as bytecode. The compiler source is in the language it implements. A produces B, which runs on the same ROM interpreter from RAM and produces C. The host transports bytes and records the result. It cannot compile after the ROM has been made.

## Board and memory

- ROM 0000–7FFF, reset at 0000. RAM 8000–FFFF. Monitor loads at most 8192 code bytes at 8000–9FFF.
- Guest addresses 0000–3FFF map to A000–DFFF and are zeroed before each run. 16-bit guest words are little-endian. E000–E7FF holds the 1024-cell operand stack, E800–EFFF the 1024-cell return stack. VM scratch state starts at F000 and the native stack grows down from FFFE. Stack underflow, overflow, and invalid memory or code offsets trap. Code in ROM and RAM uses the same offset semantics.
- MC6850 uses low I/O addresses 80 (status/control) and 81 (data), in hex. Ignore high address byte. Polled RDRF (bit 0), TDRE (bit 1). Program master reset 03, then control 15 (hex, divide by 16, 8N1, RTS asserted, IRQ off).

## Link

Byte values below are hexadecimal unless in quotes. Monitor sends 52 READY after reset or after completion. Host sends one byte 'R' to run ROM seed or 'L' to load and run RAM code. After the command and until completion, the target explicitly requests each input byte by sending 05. Host replies with one byte per request. With 'L' the first bytes requested are the binary length (2 bytes LE, valid 1–8192), then the binary payload. Later requests come from the guest. The compiler input is ASCII source followed by one NUL. Each guest output byte is sent as the two bytes [02, value]. When root returns, monitor sends 44. If it traps or rejects a command or length, it sends 45. Either status is followed by 52 READY. Output payload can contain any byte. All guest output belongs to the current run.

## Bytecode

PC, call operands and branch operands are offsets in the current bytecode image. The first instruction sits at offset 0. Opcodes in the table are decimal. Stack diagrams list the top at the right. All cells wrap modulo 65536. True is 1. Code fetch beyond the image traps.

| Opcode | Token or instruction | Stack / operand |
|---:|---|---|
| 0 | RET | Return to VM caller, root RET finishes the run |
| 1 | LIT | LE16 immediate, push |
| 2 | JMP | LE16 absolute target |
| 3 | JZ | LE16 absolute target, pop and jump if zero |
| 4 | CALL | LE16 absolute target, saves next PC on return stack |
| 5 | dup | a → a a |
| 6 | drop | a → |
| 7 | swap | a b → b a |
| 8 | over | a b → a b a |
| 9 | + | a b → a+b |
| 10 | - | a b → a-b |
| 11 | * | a b → a*b |
| 12 | = | a b → (a=b) |
| 13 | < | a b → unsigned (a<b) |
| 14 | and | a b → bitwise and |
| 15 | or | a b → bitwise or |
| 16 | xor | a b → bitwise xor |
| 17 | c@ | byte at address, zero-extend |
| 18 | c! | value address → , store low 8 bits |
| 19 | @ | read LE16 from address |
| 20 | ! | value address → , store LE16 |
| 21 | get | → byte, request serial input |
| 22 | put | byte → , sends low 8 bits |
| 23 | abort | trap |

## Source and build

- ASCII whitespace delimits tokens. Backslash starts a line comment when it starts a token. Numeric literals are unsigned decimal, 0 to 65535. Names are case sensitive. Procedures are `: name ... ;` and may call themselves and earlier procedures. Reserve primitives and control tokens as names. A definition named `main` is required. Compiler prepends JMP main and emits RET at every semicolon.
- Structured control uses `if ... then`, `if ... else ... then`, `begin ... until`, and `begin ... while ... repeat`. Cover nesting and patching. Enforce and document shared parser limits (compiler owner chooses exact limits).
- Guest compiler assembles to RAM before sending bytes and calls abort on bad input. A semantic mutation of its source changes compilation of an ordinary demo program, which is held fixed across the experiment.
- Seed compiler API `compiler.cross.compile_source(source: str) -> bytes`. The final seed is built from `compiler/self_bucketed.stack`; `compiler/self.stack` is the original implementation used in timing comparisons. The demo is `compiler/demo.stack`. A separate syntax extension is in `compiler/hex_bucketed.stack`.
- ROM API `firmware.build.build_rom(seed: bytes) -> bytes`. ROM image is exactly 32768 bytes. Keep assembly readable and reproducible. Third-party emulator must actually fetch instructions from this ROM and access the ACIA via I/O instructions. Keep the host proof in `bench/` and capture B and C via the same serial protocol used for the physical board.

## Acceptance sequence

1. Encode an independent, small VM program by hand and use it to check ROM reset, serial requests, load, VM arithmetic, output and repetition.
2. Cross compile the compiler source to A once and assemble the ROM.
3. Use only the protocol to feed source to A in ROM and receive B, then run B in RAM with that same source to receive C. Assert B = C byte-for-byte, and compare A to B as an extra independent cross-check.
4. Compile and execute the same demo with stock B and a compiler rebuilt by B from edited source. Capture both observable outputs. Optionally require modified compiler to self-reproduce under the altered language if the change is backward compatible.
5. Document exact checks, memory and board interface, output artifacts, serial run, and the difference between emulation evidence and physical timing.
