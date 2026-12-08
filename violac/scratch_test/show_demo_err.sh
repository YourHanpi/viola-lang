#!/bin/bash
cd /mnt/c/Users/muche/PycharmProjects/viola
export PYTHONHASHSEED=0
export PYTHONIOENCODING=utf-8
export VIOLA_HOME=/mnt/c/Users/muche/PycharmProjects/viola/viola_libs
timeout 300 python3 violac/src/main.py compile violac/scratch_test/readme_demo \
  -i=violac/scratch_test/readme_demo/main.vla -o=/tmp/rd_demo -j=1 \
  --clear-cache --clear-output --clear-log 2>&1 | grep -v -E '^\[(INFO|DEBUG)' | head -14
