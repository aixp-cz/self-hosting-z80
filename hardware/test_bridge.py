import unittest
from hardware.bridge import Bridge, Bus

class BridgeTests(unittest.TestCase):
    def test_decoding_and_interrupt_exclusion(self):
        for high in (0, 0x47, 0xff):
            for low in range(256):
                b=Bus(address=high*256+low, iorq=True, read=True)
                self.assertEqual(low in (0x80,0x81), b.selected)
        self.assertFalse(Bus(address=0x80, iorq=True, read=True, m1=True).selected)
        self.assertFalse(Bus(address=0x80, iorq=True, read=True, write=True).selected)

    def test_exactly_one_transaction_at_every_arrival_phase(self):
        for phase in range(16):
            for read in (False, True):
                with self.subTest(phase=phase,read=read):
                    br=Bridge(phase)
                    bus=Bus(address=0x9181, iorq=True, read=read, write=not read, data=0xa7)
                    self.assertTrue(br.wait_asserted(bus))
                    for _ in range(64): br.step(bus, 0x5a)
                    self.assertEqual(1, len(br.transactions))
                    self.assertEqual((read,1,0x5a if read else 0xa7),br.transactions[0])
                    self.assertFalse(br.wait_asserted(bus))
                    if read: self.assertEqual(0x5a,br.cpu_data(bus))
                    self.assertIsNone(br.cpu_data(Bus()))
                    br.step(Bus(),0)
                    self.assertEqual('idle',br.state)

    def test_reset_suppresses_every_output(self):
        br=Bridge(0); bus=Bus(address=0x80,iorq=True,write=True)
        for _ in range(9): br.step(bus,0)
        br.reset()
        self.assertEqual('idle',br.state)
        self.assertFalse(br.cs)
        self.assertIsNone(br.cpu_data(Bus()))
        self.assertFalse(br.wait_asserted(Bus()))

    def test_cpu_wait_then_read_sample_and_hold(self):
        br = Bridge(1)
        bus = Bus(address=0x1281, iorq=True, read=True)
        sampled = []
        for _ in range(48):
            phase = br.phase
            if phase == 8: sampled.append((br.wait_asserted(bus), br.cpu_data(bus)))
            br.step(bus, 0x5a if not br.transactions else 0xc3)
        self.assertEqual([(True, None), (False, 0x5a), (False, 0x5a)], sampled)
        self.assertEqual([(True, 1, 0x5a)], br.transactions)

    def test_repeated_cycles_need_deselection(self):
        br = Bridge(0)
        for address, read in ((0x80,False),(0x81,True),(0x80,True)):
            bus = Bus(address=address, iorq=True, read=read, write=not read, data=0x15)
            for _ in range(48): br.step(bus, 0xc7)
            for _ in range(3): br.step(Bus(), 0)
        self.assertEqual([(False,0,0x15),(True,1,0xc7),(True,0,0xc7)], br.transactions)

    def test_reset_wait_mask_even_if_port_selected(self):
        br = Bridge()
        bus = Bus(address=0x80, iorq=True, read=True)
        br.reset()
        self.assertFalse(br.wait_asserted(bus))
        phases = []
        for _ in range(64):
            phases.append(br.phase)
            br.step(bus, 0x55)
        self.assertEqual(list(range(16)) * 4, phases)
        enable = [bool(p & 8) for p in phases]
        cpu_clk = [not e for e in enable]
        self.assertEqual(4, sum(not enable[i-1] and enable[i] for i in range(1,64)))
        self.assertEqual(3, sum(not cpu_clk[i-1] and cpu_clk[i] for i in range(1,64)))
        self.assertEqual([], br.transactions)
        br.release_reset()
        self.assertTrue(br.wait_asserted(bus))

    def test_select_and_write_hold_across_enable_falling(self):
        br = Bridge(0)
        bus = Bus(address=0x80, iorq=True, write=True, data=0x96)
        for _ in range(2): br.step(bus, 0)
        self.assertFalse(br.cs)
        br.step(bus, 0)  # phase 2: select
        self.assertTrue(br.cs)
        for _ in range(13): br.step(bus, 0)  # phases 3..15
        self.assertEqual([], br.transactions)
        br.step(bus, 0)  # phase 0: E falls, write commits
        self.assertEqual([(False, 0, 0x96)], br.transactions)
        self.assertTrue(br.cs)
        br.step(bus, 0)  # phase 1
        self.assertTrue(br.cs)
        br.step(bus, 0)  # phase 2: deselect and release WAIT
        self.assertFalse(br.cs)
        self.assertFalse(br.wait_asserted(bus))

    def test_optional_fast_clock_runs_during_cpu_reset(self):
        for fast, expected in ((False, 3), (True, 31)):
            br = Bridge(fast_cpu=fast)
            br.reset()
            samples = []
            for _ in range(64):
                samples.append(br.cpu_clk)
                br.step(Bus(), 0)
            self.assertEqual(expected, sum(not samples[i-1] and samples[i] for i in range(1,64)))

if __name__ == '__main__': unittest.main()
