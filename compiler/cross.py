"""Seed cross-compiler for the tiny stack language."""
import re

class CompileError(ValueError):
    pass

PRIMITIVES = dict(zip('dup drop swap over + - * = < and or xor c@ c! @ ! get put abort'.split(), range(5, 24)))
RESERVED = set(PRIMITIVES) | {':', ';', 'if', 'else', 'then', 'begin', 'while', 'repeat', 'until'}

def compile_source(source: str) -> bytes:
    if not source.isascii() or '\0' in source:
        raise CompileError('source must be ASCII without NUL')
    tokens = []
    # Only ASCII bytes 1..32 delimit; comments end at LF.
    source = re.sub(r'(?<![^\x01-\x20])\\[^\n]*', '', source)
    tokens = [t for t in re.split(r'[\x01-\x20]+', source) if t]
    code = bytearray([2, 0, 0])
    words = {}
    control = []
    current = None
    expecting = False
    def emit(n):
        code.append(n & 255)
        if len(code) > 8192: raise CompileError('code too long')
    def word(n):
        emit(n); emit(n >> 8)
    def patch(pos, target):
        code[pos:pos+2] = bytes((target & 255, target >> 8))
    for t in tokens:
        if len(t) > 31: raise CompileError('token too long')
        if expecting:
            if t in RESERVED or t.isdecimal() or t in words or len(words) >= 128:
                raise CompileError('invalid definition name')
            words[t] = len(code); current = t; expecting = False
            continue
        if current is None:
            if t != ':': raise CompileError('expected definition')
            expecting = True; continue
        if t == ';':
            if control: raise CompileError('unclosed control')
            emit(0); current = None
        elif t in PRIMITIVES: emit(PRIMITIVES[t])
        elif t.isdecimal():
            n = int(t)
            if n > 65535: raise CompileError('literal out of range')
            emit(1); word(n)
        elif t == 'if':
            emit(3); control.append(('if',len(code))); word(0)
        elif t == 'else':
            if not control or control[-1][0] != 'if': raise CompileError('unexpected else')
            emit(2); pos=len(code); word(0); patch(control.pop()[1],len(code)); control.append(('else',pos))
        elif t == 'then':
            if not control or control[-1][0] not in ('if','else'): raise CompileError('unexpected then')
            patch(control.pop()[1],len(code))
        elif t == 'begin': control.append(('begin',len(code)))
        elif t == 'until':
            if not control or control[-1][0] != 'begin': raise CompileError('unexpected until')
            emit(3); word(control.pop()[1])
        elif t == 'while':
            if not control or control[-1][0] != 'begin': raise CompileError('unexpected while')
            emit(3); pos=len(code); word(0); control.append(('while',pos))
        elif t == 'repeat':
            if len(control)<2 or control[-1][0]!='while' or control[-2][0]!='begin': raise CompileError('unexpected repeat')
            pos=control.pop()[1]; begin=control.pop()[1]; emit(2); word(begin); patch(pos,len(code))
        elif t in words: emit(4); word(words[t])
        else: raise CompileError('unknown word: '+t)
        if len(control)>64: raise CompileError('control nesting too deep')
    if expecting or current is not None or 'main' not in words: raise CompileError('missing or incomplete main')
    patch(1, words['main'])
    return bytes(code)
