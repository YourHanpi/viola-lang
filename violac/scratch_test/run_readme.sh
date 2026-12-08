#!/bin/bash
# 280轮：验证README示例可编译运行。
cd /mnt/c/Users/muche/PycharmProjects/viola
export PYTHONHASHSEED=0
export PYTHONIOENCODING=utf-8
export VIOLA_HOME=/mnt/c/Users/muche/PycharmProjects/viola/viola_libs
for d in readme_hello readme_demo; do
  echo "== $d"
  timeout 300 python3 violac/src/main.py run "violac/scratch_test/$d" \
    -i="violac/scratch_test/$d/main.vla" -o="/tmp/rd_$d" -j=1 \
    --clear-cache --clear-output --clear-log 2>&1 | tail -4
done
