"""Build the additive hex-literal experiment from the ordinary compiler source."""
from pathlib import Path

src = Path(__file__).with_name('self.stack').read_text(encoding='ascii')
helper = '''
\\ Recognize 0x followed by one or more hexadecimal digits.
: hexnum
  0 valid ! 0 num !
  tl @ 2 < 0 = if
    tok c@ 48 = tok 1 + c@ 120 = and tl @ 2 = 0 = and if
      1 valid ! 2 idx !
      begin idx @ tl @ < while
        tok idx @ + c@ dup 48 < over 57 swap < or 0 = if
          48 -
        else
          dup 97 < over 102 swap < or 0 = if 87 - else
            dup 65 < over 70 swap < or 0 = if 55 - else drop 0 0 valid ! then
          then
        then
        num @ 4096 < if num @ 16 * + num ! else drop 0 valid ! then
        idx @ 1 + idx !
      repeat
    then
  then ;
'''
old = '''    number valid @ if 1 emit num @ word else
      lookup found @ 65535 = if fail then 4 emit found @ record 32 + @ word
    then'''
new = '''    number valid @ if 1 emit num @ word else
      hexnum valid @ if 1 emit num @ word else
        lookup found @ 65535 = if fail then 4 emit found @ record 32 + @ word
      then
    then'''
assert src.count(': compiletoken') == 1 and src.count(old) == 1
result = src.replace(': compiletoken', helper + '\n: compiletoken').replace(old, new)
Path(__file__).with_name('hex.stack').write_text(result, encoding='ascii')
Path(__file__).with_name('hex_demo.stack').write_text(': main 0x41 put 0x0a put ;\n', encoding='ascii')
