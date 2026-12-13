import io, sys, os
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.path.insert(0, 'violac/whole_test/template_runner')
import decorator

# 渲染一个变体到scratch_test（不进template_projects：跑板进行中不能动它的目录）
original = decorator.generate

def generate_to_scratch(project_id: str) -> str:
    import violac_runner_shim  # noqa
    return original(project_id)

content_template = open('violac/whole_test/template/decorator/main.vla', encoding='utf-8').read()
import random
rng = random.Random(30381000 + 0)
f1 = rng.randint(2, 6); a1 = rng.randint(1, 9)
m1 = rng.randint(f1 * 10, f1 * 10 + 50)
d1 = rng.randint(1, 40); big = rng.randint(11, 99); d2 = rng.randint(1, 40)
step = rng.randint(2, 9)
x1 = rng.randint(1, 30); x2 = rng.randint(1, 50); x3 = rng.randint(1, 50)
n1 = rng.randint(3, 12)
repl = {"${F1}": str(f1), "${A1}": str(a1), "${M1}": str(m1), "${D1}": str(d1),
        "${BIG}": str(big), "${D2}": str(d2), "${STEP}": str(step),
        "${X1}": str(x1), "${X2}": str(x2), "${X3}": str(x3), "${N1}": str(n1),
        "${PID}": "scratch"}
for k, v in repl.items():
    content_template = content_template.replace(k, v)
os.makedirs('violac/scratch_test/a281_template', exist_ok=True)
open('violac/scratch_test/a281_template/main.vla', 'w', encoding='utf-8', newline='\n').write(content_template)
print(f'f1={f1} a1={a1} m1={m1} d1={d1} big={big} d2={d2} step={step} x1={x1} x2={x2} x3={x3} n1={n1}')
