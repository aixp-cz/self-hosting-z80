from pathlib import Path
prims='dup drop swap over + - * = < and or xor c@ c! @ ! get put abort'.split()
s = r'''\ Self-hosted compiler. Scratch memory and generated code use separate ranges.
: hp 13000 ; : dc 13002 ; : depth 13004 ; : ch 13006 ; : tl 13008 ;
: num 13010 ; : idx 13012 ; : tmp 13014 ; : found 13016 ; : state 13018 ;
: mainaddr 13020 ; : mainseen 13022 ; : valid 13024 ; : rec 13026 ;
: tok 12544 ; : dict 8192 ; : controls 12600 ;
: fail abort ;
: emit hp @ 8192 < if hp @ c! hp @ 1 + hp ! else drop fail then ;
: word dup 255 and emit 256 /notused ;
'''
# No division opcode: high byte via repeated subtraction, used by all 16-bit emissions.
s=s.replace(': word dup 255 and emit 256 /notused ;', ''': high 0 swap begin dup 256 < 0 = while 256 - swap 1 + swap repeat drop ;
: word dup 255 and emit high emit ;
: patch tmp ! dup 255 and tmp @ c! high tmp @ 1 + c! ;''')
s += r'''
: nextch get dup 128 < if ch ! else drop fail then ;
: whitespace ch @ 33 < ;
: scan
  begin
    begin ch @ 0 = 0 = whitespace and while nextch repeat
    ch @ 92 = if begin ch @ 0 = 0 = ch @ 10 = 0 = and while nextch repeat 1 else 0 then
  0 = until
  0 tl !
  begin ch @ 0 = 0 = whitespace 0 = and while
    tl @ 31 < if ch @ tok tl @ + c! tl @ 1 + tl ! nextch else fail then
  repeat ;
: number
  0 num ! 1 valid ! 1 13032 ! 0 idx !
  begin idx @ tl @ < while
    tok idx @ + c@ dup 48 < over 57 >notused or if drop 0 valid ! 0 13032 ! else
      48 - num @ 6553 < if num @ 10 * + num ! else
        num @ 6553 = over 6 < and if num @ 10 * + num ! else drop 0 valid ! then
      then
    then idx @ 1 + idx !
  repeat ;
'''.replace('over 57 >notused', 'over 57 swap <')
s += r'''
: record dict swap 34 * + ;
: lookup
  65535 found ! 0 idx !
  begin idx @ dc @ < while
    idx @ record rec !
    rec @ c@ tl @ = if
      1 valid ! 0 tmp !
      begin tmp @ tl @ < while
        tok tmp @ + c@ rec @ 1 + tmp @ + c@ = 0 = if 0 valid ! then
        tmp @ 1 + tmp !
      repeat
      valid @ if idx @ found ! then
    then idx @ 1 + idx !
  repeat ;
: addname
  dc @ 128 < 0 = if fail then
  lookup found @ 65535 = 0 = if fail then
  dc @ record rec ! tl @ rec @ c! 0 idx !
  begin idx @ tl @ < while tok idx @ + c@ rec @ 1 + idx @ + c! idx @ 1 + idx ! repeat
  hp @ rec @ 32 + ! dc @ 1 + dc ! ;
: pushctrl
  depth @ 64 < 0 = if fail then
  controls depth @ 4 * + dup 13028 ! !
  13028 @ 2 + ! depth @ 1 + depth ! ;
: popctrl depth @ 0 = if fail then depth @ 1 - depth ! ;
: ctype controls depth @ 1 - 4 * + @ ;
: cval controls depth @ 1 - 4 * + 2 + @ ;
: need depth @ 0 = if fail then ctype = 0 = if fail then ;
'''
# tests dispatch through exact byte comparisons
allnames=prims+[':', ';','if','else','then','begin','while','repeat','until']
def cond(t):
 return 'tl @ %d = '%len(t)+''.join('tok %d + c@ %d = and '%(i,ord(c)) for i,c in enumerate(t))
s += ': reserved\n'
for t in allnames: s += '  '+cond(t)+'if 1 exitnotused then\n'
# no early return: use variable
s=s.replace(': reserved\n', ': reserved\n  0 found !\n').replace('if 1 exitnotused then','if 1 found ! then')
s += '  found @ ;\n'
s += r'''
: define
  scan tl @ 0 = if fail then reserved if fail then number 13032 @ if fail then
  addname
'''
s += '  '+cond('main')+'if 1 mainseen ! hp @ mainaddr ! then\n'
s += '  1 state ! ;\n'
s += ': compiletoken\n'
# dispatch if cascade, each branch marks done global 13030, avoid nesting huge
s += '  0 13030 !\n'
for i,t in enumerate(prims,5): s += '  '+cond(t)+f'if {i} emit 1 13030 ! then\n'
controls={
';':'depth @ 0 = 0 = if fail then 0 emit 0 state !',
'if':'3 emit hp @ 1 pushctrl 0 word',
'else':'1 need 2 emit hp @ 0 word cval hp @ swap patch popctrl 2 pushctrl',
 'then':'depth @ 0 = if fail then ctype 1 = ctype 2 = or 0 = if fail then cval hp @ swap patch popctrl',
'begin':'hp @ 3 pushctrl',
'until':'3 need 3 emit cval word popctrl',
'while':'3 need 3 emit hp @ 4 pushctrl 0 word',
'repeat':'4 need cval popctrl 3 need 2 emit cval word popctrl hp @ swap patch',
}
for t,body in controls.items(): s += '  '+cond(t)+'if '+body+' 1 13030 ! then\n'
s += r'''
  13030 @ 0 = if
    number valid @ if 1 emit num @ word else
      lookup found @ 65535 = if fail then 4 emit found @ record 32 + @ word
    then
  then ;
: main
  3 hp ! 0 dc ! 0 depth ! 0 state ! 0 mainseen !
  2 0 c! nextch
  begin scan tl @ 0 = 0 = while
    state @ 0 = if
'''
s += '      '+cond(':')+'if define else fail then\n'
s += r'''    else compiletoken then
  repeat
  state @ mainseen @ 0 = or if fail then
  mainaddr @ 1 patch
  0 idx ! begin idx @ hp @ < while idx @ c@ put idx @ 1 + idx ! repeat ;
'''
Path('compiler/self.stack').write_text(s,encoding='ascii')
Path('compiler/demo.stack').write_text(': main 65 put 10 put ;\n',encoding='ascii')



