#!/bin/zsh
set -e
cd -- "$(dirname -- "$0")"
if [[ ! -x .venv/bin/python ]]; then
  print "请先在此目录运行：python3 -m venv .venv"
  print "然后运行：.venv/bin/python -m pip install -e ."
  read "reply?按回车退出"
  exit 1
fi
.venv/bin/python -m studio_runner
read "reply?按回车关闭窗口"
