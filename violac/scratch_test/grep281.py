import io, sys, os, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
pat = re.compile(r'global_resource_manager\$(queue|enqueueRequest|drainRequests)\b')
for root, dirs, files in os.walk('viola_libs'):
    dirs[:] = [d for d in dirs if d not in ('build', '__pycache__')]
    for f in files:
        if f.endswith(('.c', '.h')):
            path = os.path.join(root, f)
            for i, line in enumerate(open(path, encoding='utf-8', errors='replace').read().splitlines(), start=1):
                if pat.search(line):
                    print(f'{path}:{i}: {line.strip()}')
