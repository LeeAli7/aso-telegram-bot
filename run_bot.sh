#!/usr/bin/env bash
set +m
cd /home/ali/projects/Aso-z || exit 1
source .venv/bin/activate
exec python3 -u bot.py > /tmp/bot_new.log 2>&1
