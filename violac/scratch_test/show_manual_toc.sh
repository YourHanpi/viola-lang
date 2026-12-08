#!/bin/bash
cd /mnt/c/Users/muche/PycharmProjects/viola
echo "=== manual threads sections:"
grep -n 'threads\|addThread\|StackA\|任务队列' manual_zh.md | head -20
echo "=== manual headings:"
grep -n '^## \|^# ' manual_zh.md | head -40
