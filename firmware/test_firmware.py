import unittest

import z80

from firmware.build import build_rom


class FirmwareTests(unittest.TestCase):
    def machine(self, seed=b"\x00"):
        machine = z80.Z80Machine()
        machine.memory[:0x8000] = build_rom(seed)
        incoming, outgoing, control = bytearray(), bytearray(), bytearray()

        def input_port(port):
            if port & 0xFF == 0x80:
                return 2 | bool(incoming)
            if port & 0xFF == 0x81:
                return incoming.pop(0) if incoming else 0
            return 0

        def output_port(port, value):
            if port & 0xFF == 0x80:
                control.append(value)
            elif port & 0xFF == 0x81:
                outgoing.append(value)
                if value == 0x45:
                    machine._trap_ix = machine.ix

        machine.set_input_callback(input_port)
        machine.set_output_callback(output_port)
        machine._trap_ix = None

        def run_until_output(count):
            for _ in range(500):
                machine.ticks_to_stop = 10000
                machine.run()
                if len(outgoing) >= count:
                    return
            self.fail(f"ROM stalled before {count} output bytes; got {outgoing[-20:].hex()}")

        return machine, incoming, outgoing, control, run_until_output

    def test_seed_get_output_and_repeat_from_rom_protocol(self):
        # Hand-encoded independently of any compiler: LIT 0x01ff, PUT,
        # GET, PUT, RET. Checks 16-bit little-endian fetch, output framing,
        # request/reply framing, root RET, and clean subsequent run.
        seed = bytes((1, 0xFF, 0x01, 22, 21, 22, 0))
        machine, incoming, outgoing, control, run_until_output = self.machine(seed)

        run_until_output(1)
        self.assertEqual(outgoing, b"R")
        incoming.extend(b"R")
        run_until_output(4)  # [02, FF], then guest's 05 request
        self.assertEqual(outgoing, bytes((0x52, 0x02, 0xFF, 0x05)))
        incoming.extend((0xA6,))
        run_until_output(8)
        self.assertEqual(outgoing, bytes((0x52, 0x02, 0xFF, 0x05, 0x02, 0xA6, 0x44, 0x52)))
        incoming.extend(b"R")
        run_until_output(11)
        self.assertEqual(outgoing[-3:], bytes((0x02, 0xFF, 0x05)))
        incoming.extend((0x5C,))
        run_until_output(15)
        self.assertEqual(outgoing[-4:], bytes((0x02, 0x5C, 0x44, 0x52)))
        self.assertEqual(control[:2], bytes((3, 21)))

    def test_load_arithmetic_and_recovery_from_bad_command(self):
        machine, incoming, outgoing, _, run_until_output = self.machine()
        run_until_output(1)
        incoming.extend(b"L")
        # LIT ffff; LIT 2; ADD; PUT; RET. Sum wraps to one.
        program = bytes((1, 0xFF, 0xFF, 1, 2, 0, 9, 22, 0))
        incoming.extend((len(program), 0))
        incoming.extend(program)
        run_until_output(1 + 2 + len(program) + 3)
        self.assertEqual(outgoing[0], 0x52)
        self.assertEqual(outgoing[-4:], bytes((0x02, 1, 0x44, 0x52)))
        incoming.extend(b"?")
        run_until_output(len(outgoing) + 2)
        self.assertEqual(outgoing[-2:], bytes((0x45, 0x52)))

    def test_maximum_load_length_8192_is_accepted(self):
        _, incoming, outgoing, _, run_until_output = self.machine()
        run_until_output(1)
        incoming.extend(b"L\x00\x20")
        incoming.extend(bytes(8192))  # first opcode is RET
        # READY + length and payload request bytes + DONE + READY.
        run_until_output(1 + 2 + 8192 + 2)
        self.assertEqual(outgoing[-2:], bytes((0x44, 0x52)))
        self.assertEqual(outgoing.count(0x05), 2 + 8192)

    def test_fetch16_accepts_two_bytes_at_image_end(self):
        machine, incoming, outgoing, _, run_until_output = self.machine()
        run_until_output(1)
        # LIT has exactly two operand bytes. It must consume them, then trap
        # on the following opcode fetch at offset == size.
        code = bytes((1, 0x34, 0x12))
        incoming.extend(b"L" + bytes((len(code), 0)) + code)
        run_until_output(1 + 2 + len(code) + 2)
        self.assertEqual(outgoing[-2:], bytes((0x45, 0x52)))
        self.assertEqual(machine._trap_ix, 0x8000 + len(code))

    def test_direct_over_and_dup_at_stack_capacity(self):
        _, incoming, outgoing, _, run_until_output = self.machine()
        run_until_output(1)
        # OVER grows a 1023-cell stack to the exact 1024-cell limit.
        code = bytes((1, 1, 0)) * 1023 + bytes((8, 0))
        incoming.extend(b"L" + len(code).to_bytes(2, "little") + code)
        run_until_output(1 + 2 + len(code) + 2)
        self.assertEqual(outgoing[-2:], bytes((0x44, 0x52)))

        # DUP at the 1024-cell limit must trap without writing beyond E7FF.
        code = bytes((1, 1, 0)) * 1024 + bytes((5,))
        incoming.extend(b"L" + len(code).to_bytes(2, "little") + code)
        run_until_output(len(outgoing) + 2 + len(code) + 2)
        self.assertEqual(outgoing[-2:], bytes((0x45, 0x52)))

    def test_guest_memory_and_stack_permutations(self):
        _, incoming, outgoing, _, run_until_output = self.machine()
        run_until_output(1)
        # Hand-encoded: store/fetch 0x006a at 13000; c!/c@ at 16383;
        # then swap and over, emitting each cell to observe ordering.
        program = bytes((
            1, 106, 0, 1, 200, 50, 20,       # 106 13000 !
            1, 200, 50, 19, 22,              # 13000 @ put
            1, 170, 0, 1, 255, 63, 18,       # 170 16383 c!
            1, 255, 63, 17, 22,              # 16383 c@ put
            1, 17, 0, 1, 34, 0, 7, 22, 22,  # 17 34 swap put put
            1, 51, 0, 1, 68, 0, 8, 22, 22, 22, 0,
        ))
        incoming.extend(b"L" + bytes((len(program), 0)) + program)
        run_until_output(1 + 2 + len(program) + 16)
        self.assertEqual(outgoing[-16:], bytes((
            2, 106, 2, 170, 2, 17, 2, 34,
            2, 51, 2, 68, 2, 51, 0x44, 0x52,
        )))


if __name__ == "__main__":
    unittest.main()
