import io, sys, os
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
projects = sorted(name for name in os.listdir('violac/whole_test/template_projects')
                  if os.path.isdir(os.path.join('violac/whole_test/template_projects', name)))
targets = ['concurrency_hunt_0', 'generic_dispatch_5', 'json280class_2', 'module_alias_5',
           'module_dupsym271_7', 'os_test_5', 'stdlib_edge_2', 'stdlib_full_7']
print('total:', len(projects))
for t in targets:
    idx = next((i for i, p in enumerate(projects) if p == t), None)
    print(f'{t}: index {idx}')
