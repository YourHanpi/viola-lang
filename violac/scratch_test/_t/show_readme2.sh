#!/bin/bash
cd /mnt/c/Users/muche/PycharmProjects/viola
grep -n '^#' README_zh.md
echo "---"
sed -n '140,139p' README_zh.md
