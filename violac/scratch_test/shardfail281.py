import io, sys, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
tags = ['a60', 'a210', 'a300', 'a360', 'b450', 'b600']
for tag in tags:
    path = rf'C:\Users\muche\AppData\Local\Temp\opencode\winsh_{tag}.log'
    text = open(path, encoding='utf-8', errors='replace').read().replace(chr(0), '')
    lines = text.splitlines()
    print(f'===== {tag} full log ({len(lines)} lines):')
    for l in lines:
        print('    ' + l[:170])
