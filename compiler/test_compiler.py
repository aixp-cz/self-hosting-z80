import unittest
from pathlib import Path
from compiler import compile_source, CompileError
from compiler.refvm import run

ROOT = Path(__file__).parent
SELF = (ROOT / 'self.stack').read_text(encoding='ascii')

class CompilerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.seed = compile_source(SELF)

    def test_self_reproduction(self):
        self.assertEqual(self.seed, run(self.seed, SELF.encode('ascii')))

    def test_differential_cases(self):
        cases = [
            ': down dup if 1 - down else drop then ; : main 4 down 3 begin dup while 1 - repeat drop 65 put ;',
            '\\ comment with whitespace\n : main 0 65535 256 255 6553 drop drop drop drop drop ;',
            ': main ' + '1 if ' * 60 + '0 drop ' + 'else 1 drop then ' * 60 + ' ;',
            ''.join(': w%d %d drop ; ' % (i, i) for i in range(127)) + ': main w0 w126 ;',
            ': main 3 begin 1 - dup 0 = until drop ;',
        ]
        for source in cases:
            with self.subTest(source=source[:60]):
                self.assertEqual(compile_source(source), run(self.seed, source.encode()))

    def test_semantic_mutation_changes_demo(self):
        mutant_source = SELF.replace('1 emit num @ word', '1 emit num @ 1 + word')
        self.assertNotEqual(mutant_source, SELF)
        mutant = run(self.seed, mutant_source.encode())
        demo = (ROOT / 'demo.stack').read_bytes()
        self.assertEqual(b'A\n', run(run(self.seed, demo), b''))
        self.assertEqual(b'B\x0b', run(run(mutant, demo), b''))

    def test_added_syntax_self_reproduces(self):
        source = (ROOT / 'hex.stack').read_bytes()
        hex_compiler = run(self.seed, source)
        self.assertEqual(hex_compiler, run(hex_compiler, source))
        demo = (ROOT / 'hex_demo.stack').read_bytes()
        with self.assertRaises(RuntimeError): run(self.seed, demo)
        self.assertEqual(b'A\n', run(run(hex_compiler, demo), b''))
        for literal in ('0x0', '0xFFFF', '0xdead', '0x00aA'):
            run(hex_compiler, (': main ' + literal + ' drop ;').encode())
        for literal in ('0x', '0x10000', '0xzz'):
            with self.assertRaises(RuntimeError): run(hex_compiler, (': main ' + literal + ' drop ;').encode())

    def test_grouped_keyword_experiment_preserves_compilation(self):
        grouped_source = (ROOT / 'self_length_grouped.stack').read_bytes()
        grouped = compile_source(grouped_source.decode('ascii'))
        self.assertEqual(grouped, run(grouped, grouped_source))
        self.assertEqual(self.seed, run(grouped, SELF.encode('ascii')))
        for source in (': main 65535 drop ;', ': main 1 if 2 else 3 then drop ;',
                       ': main 3 begin 1 - dup while repeat drop ;'):
            self.assertEqual(compile_source(source), run(grouped, source.encode()))
        for source in (': main 65536 ;', ': main then ;', ': if ; : main ;'):
            with self.assertRaises(RuntimeError):
                run(grouped, source.encode())

    def test_bucketed_lookup_collisions_and_self_reproduction(self):
        candidate = (ROOT / 'self_bucketed.stack').read_bytes()
        bucketed = compile_source(candidate.decode('ascii'))
        self.assertEqual(bucketed, run(bucketed, candidate))
        self.assertEqual(self.seed, run(bucketed, SELF.encode('ascii')))
        source = ''.join(': a%03d %d drop ; ' % (i, i) for i in range(127))
        source += ': main a000 a001 a126 ;'
        self.assertEqual(compile_source(source), run(bucketed, source.encode()))
        with self.assertRaises(RuntimeError):
            run(bucketed, b': aa ; : ab ; : aa ; : main ;')

    def test_optimizations_keep_both_mutations(self):
        original_hex = (ROOT / 'hex.stack').read_text(encoding='ascii')
        helper = original_hex[original_hex.index('\\ Recognize 0x'):original_hex.index(': compiletoken')]
        old = '''    number valid @ if 1 emit num @ word else
      lookup found @ 65535 = if fail then 4 emit found @ record 32 + @ word
    then'''
        new = '''    number valid @ if 1 emit num @ word else
      hexnum valid @ if 1 emit num @ word else
        lookup found @ 65535 = if fail then 4 emit found @ record 32 + @ word
      then
    then'''
        for filename in ('self_length_grouped.stack', 'self_bucketed.stack'):
            with self.subTest(filename=filename):
                source = (ROOT / filename).read_text(encoding='ascii')
                self.assertEqual(source.count('1 emit num @ word'), 1)
                self.assertEqual(source.count(old), 1)
                seed = compile_source(source)
                modified = source.replace('1 emit num @ word', '1 emit num @ 1 + word')
                mutant = run(seed, modified.encode())
                self.assertEqual(b'B\x0b', run(run(mutant, (ROOT / 'demo.stack').read_bytes()), b''))
                extended = source.replace(': compiletoken', helper + ': compiletoken').replace(old, new)
                if filename == 'self_bucketed.stack':
                    self.assertEqual(extended, (ROOT / 'hex_bucketed.stack').read_text(encoding='ascii'))
                extended_bytes = extended.encode()
                hex_compiler = run(seed, extended_bytes)
                self.assertEqual(hex_compiler, run(hex_compiler, extended_bytes))
                demo = (ROOT / 'hex_demo.stack').read_bytes()
                self.assertEqual(b'A\n', run(run(hex_compiler, demo), b''))

    def test_rejects_bad_sources_without_output(self):
        for source in (': other 1 ;', ': main missing ;', ': main 1 if 2 ;', ': 65536 ; : main ;', ': main 65536 ;', ': main else ;', ': main ' + '1 if '*65 + 'then '*65 + ';'):
            with self.subTest(source=source[:60]):
                with self.assertRaises(CompileError): compile_source(source)
                with self.assertRaises(RuntimeError): run(self.seed, source.encode())

if __name__ == '__main__': unittest.main()
