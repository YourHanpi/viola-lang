#!/bin/bash
# 280轮：WSL全量（重新生成 + 3路并行分片）。
cd /mnt/c/Users/muche/PycharmProjects/viola/violac/whole_test
export PYTHONHASHSEED=0
export PYTHONIOENCODING=utf-8
python3 generate_test.py 8 > /dev/null 2>&1
echo "GEN=$?"
shard_a() {
  for s in 0 30 60 90 120 150 180 210 240; do
    timeout 7200 python3 run_full_test.py "$s" $((s+30)) > "/tmp/wsh_$s.log" 2>&1
    echo "shard $s exit=$?"
  done
}
shard_b() {
  for s in 270 300 330 360 390 420 450 480 510; do
    timeout 7200 python3 run_full_test.py "$s" $((s+30)) > "/tmp/wsh_$s.log" 2>&1
    echo "shard $s exit=$?"
  done
}
shard_c() {
  for s in 540 570 600 630 660 690 720 750; do
    timeout 7200 python3 run_full_test.py "$s" $((s+30)) > "/tmp/wsh_$s.log" 2>&1
    echo "shard $s exit=$?"
  done
}
shard_a &
shard_b &
shard_c &
wait
echo ALL-SHARDS-DONE
