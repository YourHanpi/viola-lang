#!/bin/bash
# 280轮：跑一批探针（run模式）。
cd /mnt/c/Users/muche/PycharmProjects/viola
export PYTHONHASHSEED=0
export PYTHONIOENCODING=utf-8
export VIOLA_HOME=/mnt/c/Users/muche/PycharmProjects/viola/viola_libs
for d in "$@"; do
  if [ -f "violac/scratch_test/$d/main.vla" ]; then main="violac/scratch_test/$d/main.vla"; else main=$(ls violac/scratch_test/$d/*.vla | head -1); fi
  timeout 300 python3 violac/src/main.py run "violac/scratch_test/$d" \
    -i="$main" -o="/tmp/pr_$d" -j=1 --clear-cache --clear-output --clear-log > "/tmp/pr_$d.log" 2>&1
  rc=$?
  err=$(grep -m1 -E 'CompilerException|InternalCompilerException' "/tmp/pr_$d.log")
  out=$(grep -A1 '=== 运行输出' "/tmp/pr_$d.log" | tail -1)
  echo "[$d] rc=$rc ${err:-$out}"
done
