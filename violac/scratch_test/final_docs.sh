#!/bin/bash
cd /mnt/c/Users/muche/PycharmProjects/viola
echo "=== README_zh.md headings:"
grep -n '^#' README_zh.md
echo "=== README.md headings:"
grep -n '^#' README.md
echo "=== CHANGELOG headings:"
grep -n '^## ' CHANGELOG.md
echo "=== cross-links exist:"
test -f LICENSE && echo LICENSE-OK
test -f manual_zh.md && echo MANUAL-OK
test -f grammar_zh.md && echo GRAMMAR-OK
test -f versions_dev_plan_zh.md && echo PLAN-OK
test -f viola_lib_dev_plan_zh.md && echo LIBPLAN-OK
git diff --check -- README_zh.md README.md CHANGELOG.md; echo CHECK=$?
