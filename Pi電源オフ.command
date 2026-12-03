#!/bin/zsh
# ダブルクリックで Pi の電源を安全に切る
"${0:A:h}/tools/pi-off.sh"
echo
read -k1 "?何かキーを押すと閉じます…"
