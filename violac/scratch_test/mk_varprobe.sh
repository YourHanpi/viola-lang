#!/bin/bash
cd /mnt/c/Users/muche/PycharmProjects/viola
cat > /tmp/varprobe/main.vla 2>/dev/null || mkdir -p /tmp/varprobe && cat > /tmp/varprobe/main.vla <<'EOF'
import viola.io;

int32 g = 5;

fn target(int32 a, int32 b) -> (int32 result) {
    result = a + b;
}

auto wrapped = target;

sq main() -> () {
    viola.io.print(wrapped(1, 2).toString() + "\n");
    viola.io.print(g.toString() + "\n");
}
EOF
export PYTHONHASHSEED=0 PYTHONIOENCODING=utf-8 VIOLA_HOME=/mnt/c/Users/muche/PycharmProjects/viola/viola_libs
timeout 300 python3 violac/src/main.py compile /tmp/varprobe -i=/tmp/varprobe/main.vla -o=/tmp/varprobe/out -j=1 --clear-cache --clear-output --clear-log > /tmp/varprobe.log 2>&1
echo RC=$?
sed -n '1,40p' violac/scratch_test/_t/varprobe_cmd.txt 2>/dev/null
cp /tmp/varprobe/__viola_cache__/main.vla.vlacmd0 violac/scratch_test/_t/varprobe_cmd.txt 2>/dev/null || find /tmp/varprobe -name '*.vlacmd*' | head
