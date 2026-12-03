#!/bin/bash
# 每日汇总当天我的 git 提交与未提交改动，写入 Work Log 站点。
# 用法：./daily_push.sh          （日期取今天）
#       ./daily_push.sh 2026-12-01
set -e
cd "$(dirname "$0")"
D="${1:-$(date +%Y-%m-%d)}"
PW=$(sed -n 's/^WORKLOG_PASSWORD=//p' ../.dev.vars | head -1 | tr -d '\r\n')
export WORKLOG_PASSWORD="$PW"
mkdir -p out
python3 scan_git.py --since "$D" --md-out "out/$D.md" --push
