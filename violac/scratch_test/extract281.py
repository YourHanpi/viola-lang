import io, sys, os
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
text = open('manual_zh.md', encoding='utf-8').read()
start = text.find('### 装饰器')
end = text.find('## 数组', start)
example = text[start:end]
fence = '```viola'
vs = example.find(fence)
ve = example.find('\n```', vs + len(fence))
code = example[vs + len(fence):ve].strip()
os.makedirs('violac/scratch_test/a281_manual', exist_ok=True)
with open('violac/scratch_test/a281_manual/main.vla', 'w', encoding='utf-8', newline='\n') as f:
    f.write(code + '\n')
print(code)
