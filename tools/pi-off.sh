#!/bin/zsh
# Pi の電源を安全に切る（Mac で実行）
# 使い方: tools/pi-off.sh
# 1) Pi に poweroff を送る  2) Pi が応答しなくなるまで待つ  3) 抜いてよいと知らせる
#
# 接続先は次の順で決まります（後のものが優先）:
#   既定値: ユーザー pi、ホスト raspberrypi.local
#   tools/pi.conf（あれば読み込む。Git には入れない）  例:
#       PI_USER=user
#       PI_HOSTS=(raspberrypi.local 192.168.1.50)
#   環境変数: PI_USER=user PI_HOST=192.168.1.50 tools/pi-off.sh
# SSH は鍵認証が前提です（パスワードは聞きません）。

ENV_USER=$PI_USER ENV_HOST=$PI_HOST
PI_USER=pi
PI_HOSTS=(raspberrypi.local)

CONF="${0:A:h}/pi.conf"
[[ -f $CONF ]] && source "$CONF"
[[ -n $ENV_USER ]] && PI_USER=$ENV_USER
[[ -n $ENV_HOST ]] && PI_HOSTS=($ENV_HOST)

SSH_OPTS=(-o ConnectTimeout=5 -o BatchMode=yes)

target=""
for h in $PI_HOSTS; do
  if ssh $SSH_OPTS $PI_USER@$h true 2>/dev/null; then
    target=$h
    break
  fi
done

if [[ -z $target ]]; then
  echo "❌ Pi に接続できません（$PI_USER@ ${PI_HOSTS[*]}）。"
  echo "   すでに電源が切れているか、ネットワーク・ユーザー名・SSH 鍵を確認してください。"
  echo "   接続先の変更は tools/pi.conf で（スクリプト冒頭のコメント参照）。"
  exit 1
fi

echo "🔌 $PI_USER@$target に電源オフを送ります…"
ssh $SSH_OPTS $PI_USER@$target 'sudo systemctl poweroff' 2>/dev/null

echo -n "⏳ 停止を待っています"
for i in {1..60}; do
  if ! ping -c 1 -t 1 $target >/dev/null 2>&1; then
    # ネットワークが止まってからも少しだけ書き込みが続くので、念のため待つ
    for j in {1..10}; do echo -n "."; sleep 1; done
    echo
    echo "✅ 停止しました。緑のランプが消えていれば、電源を抜いて OK です。"
    exit 0
  fi
  echo -n "."
  sleep 1
done

echo
echo "⚠ 60 秒たっても Pi が応答しています。ランプの様子を確認してください。"
exit 1
