"""Add the existing hexadecimal syntax experiment to the bucketed compiler."""
from pathlib import Path
root = Path(__file__).parent
source = (root / 'self_bucketed.stack').read_text(encoding='ascii')
original = (root / 'hex.stack').read_text(encoding='ascii')
helper = original[original.index('\\ Recognize 0x'):original.index(': compiletoken')]
old = '''    number valid @ if 1 emit num @ word else
      lookup found @ 65535 = if fail then 4 emit found @ record 32 + @ word
    then'''
new = '''    number valid @ if 1 emit num @ word else
      hexnum valid @ if 1 emit num @ word else
        lookup found @ 65535 = if fail then 4 emit found @ record 32 + @ word
      then
    then'''
assert source.count(': compiletoken') == 1 and source.count(old) == 1
result = source.replace(': compiletoken', helper + ': compiletoken').replace(old, new)
(root / 'hex_bucketed.stack').write_text(result, encoding='ascii')
