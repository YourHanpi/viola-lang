import io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
text = open('violac/scratch_test/a284_extuse/out/main.vla.h', 'rb').read().decode('utf-8', errors='replace')
lines = text.splitlines()
print('total:', len(lines))
needle1 = 'ext$Cat'
needle2 = 'IMPORT_ext'
for i, l in enumerate(lines):
    if needle1 in l or needle2 in l:
        print(f'{i}: {l[:140]}')
