#!/bin/bash
cd /mnt/c/Users/muche/PycharmProjects/viola
sed -n '1,80p' violac/src/maker/build_driver.py | head -80
echo "=== main.py usage text:"
grep -n -A20 'def print_build_help\|Usage' violac/src/maker/build_driver.py | head -40
