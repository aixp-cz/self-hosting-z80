"""Build a separate experiment that groups keyword checks by token length."""
from pathlib import Path
import re
root = Path(__file__).parent
source = (root / 'self.stack').read_text(encoding='ascii')

def group_section(text):
    groups = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        match = re.fullmatch(r'  tl @ (\d+) = (.*)', line)
        if not match:
            raise ValueError(f'unexpected generated dispatch line: {line!r}')
        size = int(match.group(1))
        body = match.group(2).replace(' = and ', ' = ', 1)
        groups.setdefault(size, []).append('    ' + body)
    return ''.join(f'  tl @ {size} = if\n' + '\n'.join(lines) + '\n  then\n'
                   for size, lines in sorted(groups.items()))

start = source.index(': reserved\n  0 found !\n') + len(': reserved\n  0 found !\n')
end = source.index('  found @ ;', start)
source = source[:start] + group_section(source[start:end]) + source[end:]
start = source.index(': compiletoken\n  0 13030 !\n') + len(': compiletoken\n  0 13030 !\n')
end = source.index('  13030 @ 0 = if', start)
source = source[:start] + group_section(source[start:end]) + source[end:]
(root / 'self_length_grouped.stack').write_text(source, encoding='ascii')
