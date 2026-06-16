#!/bin/bash
exec > >(cat) 2>&1
cd "$(dirname "$0")"
export PYTHONPATH=".venv/Lib/site-packages${PYTHONPATH:+:$PYTHONPATH}"
exec "C:/Users/muham/AppData/Roaming/uv/python/cpython-3.11-windows-x86_64-none/python.exe" -u bot.py
