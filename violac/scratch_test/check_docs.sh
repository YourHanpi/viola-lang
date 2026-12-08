#!/bin/bash
cd /mnt/c/Users/muche/PycharmProjects/viola
file README_zh.md README.md CHANGELOG.md
wc -l README_zh.md README.md CHANGELOG.md
git diff --check -- README_zh.md README.md CHANGELOG.md
echo CHECK=$?
