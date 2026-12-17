import io, sys, os
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.path.insert(0, 'violac/src')
from frontend.lexer import Lexer
src = os.path.abspath('violac/scratch_test/a284_extuse/dbg_lex.vla')
l = Lexer(os.path.abspath('violac/scratch_test/a284_extuse'))
tokens = l.lex(src)
for t in tokens:
    if t.type[0] in ('_BLANK', '_COMMENT'):
        continue
    print(repr(t.text), t.type)
