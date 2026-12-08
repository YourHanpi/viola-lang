#!/bin/bash
# 280轮：WSL剩余分片补跑（3路并行）。
cd /mnt/c/Users/muche/PycharmProjects/viola/violac/whole_test
export PYTHONHASHSEED=0
export PYTHONIOENCODING=utf-8
shard_a() {
  for s in 180 210 240; do
    timeout 7200 python3 run_full_test.py "$s" $((s+30)) > "/tmp/wsh_$s.log" 2>&1
    echo "shard $s exit=$?"
  done
}
shard_b() {
  for s in 450 480 510; do
    timeout 7200 python3 run_full_test.py "$s" $((s+30)) > "/tmp/wsh_$s.log" 2>&1
    echo "shard $s exit=$?"
  done
}
shard_c() {
  for s in 690 720 750; do
    timeout 7200 python3 run_full_test.py "$s" $((s+30)) > "/tmp/wsh_$s.log" 2>&1
    echo "shard $s exit=$?"
  done
}
shard_a &
shard_b &
shard_c &
wait
echo REST-SHARDS-DONE
