#!/bin/bash
cd /mnt/c/Users/muche/PycharmProjects/viola
grep -n '^#' README_zh.md
echo "---tail---"
tail -20 README_zh.md
