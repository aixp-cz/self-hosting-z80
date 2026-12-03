"""Independent compiler experiment: bucket definition lookup by first byte and length."""
from pathlib import Path
root = Path(__file__).parent
source = (root / 'self_length_grouped.stack').read_text(encoding='ascii')
source = source.replace(': lookup\n', ': bucket tok c@ tl @ + 127 and 2 * 13100 + ;\n: link 13356 swap 2 * + ;\n: lookup\n', 1)
old = '''  65535 found ! 0 idx !
  begin idx @ dc @ < while
    idx @ record rec !'''
new = '''  65535 found ! bucket @ idx !
  begin idx @ 0 = 0 = while
    idx @ 1 - record rec !'''
assert source.count(old) == 1
source = source.replace(old,new,1)
old = '''      valid @ if idx @ found ! then
    then idx @ 1 + idx !'''
new = '''      valid @ if idx @ 1 - found ! then
    then idx @ 1 - link @ idx !'''
assert source.count(old) == 1
source = source.replace(old,new,1)
old = '''  hp @ rec @ 32 + ! dc @ 1 + dc ! ;'''
new = '''  hp @ rec @ 32 + !
  bucket @ dc @ link ! dc @ 1 + bucket !
  dc @ 1 + dc ! ;'''
assert source.count(old) == 1
source = source.replace(old,new,1)
(root / 'self_bucketed.stack').write_text(source, encoding='ascii')
