#!/bin/bash
# 278轮WSL/GCC全量分片跑板（3路并行；每片30工程、单片超时7200秒）。
# 用法：wsl bash run_shards_wsl.sh
cd /mnt/c/Users/muche/PycharmProjects/viola/violac/whole_test
export PYTHONHASHSEED=0
export PYTHONIOENCODING=utf-8

shard_a() {
  for s in 0 30 60 90 120 150 180 210 240; do
    timeout 7200 python3 run_full_test.py "$s" $((s+30)) > "/tmp/sh_$s.log" 2>&1
    echo "shard $s exit=$?"
  done
}
shard_b() {
  for s in 270 300 330 360 390 420 450 480 510; do
    timeout 7200 python3 run_full_test.py "$s" $((s+30)) > "/tmp/sh_$s.log" 2>&1
    echo "shard $s exit=$?"
  done
}
shard_c() {
  for s in 540 570 600 630 660 690 720 750; do
    timeout 7200 python3 run_full_test.py "$s" $((s+30)) > "/tmp/sh_$s.log" 2>&1
    echo "shard $s exit=$?"
  done
}
shard_a &
shard_b &
shard_c &
wait
echo ALL-SHARDS-DONE
