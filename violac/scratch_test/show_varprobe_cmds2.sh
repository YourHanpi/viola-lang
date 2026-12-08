#!/bin/bash
cd /mnt/c/Users/muche/PycharmProjects/viola/violac/scratch_test/a280_varprobe
grep -v SET_INFO __viola_cache__/main.vla.vlacmd0 2>/dev/null | sed -n '28,60p'
