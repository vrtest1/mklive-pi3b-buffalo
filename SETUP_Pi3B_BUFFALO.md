# マリオカート ライブ ホームサーキットを Switch なしで動かす
## Raspberry Pi 3B ＋ BUFFALO WLI-UC-GNM（RT3070）セットアップ・インストールガイド

[xmrius/mk-live](https://github.com/xmrius/mk-live)（OpenKart SDK）を使い、**Raspberry Pi 3B** と **BUFFALO WLI-UC-GNM**（Ralink RT3070）の組み合わせでカートを動かす手順をまとめました。ペアリング、操作、**720p・約 30fps・遅延 0.5 秒以下の映像**まで動いています。

mk-live で動作確認されている USB Wi-Fi は Atheros AR9271 だけです。RT3070 と Pi 3B の組み合わせで動かすには、ここに書いた追加の対策が必要でした。

> 動作確認: 2026-12-03 / Raspberry Pi OS（Debian 12 bookworm, 64-bit）/ kernel 6.12.20+rpt-rpi-v8 / mk-live `d8cc8cd`（2026-09-28）/ カート本体 system 2.4

---

## 目次

1. [結果](#1-結果)
2. [必要なもの](#2-必要なもの)
3. [全体の流れ](#3-全体の流れ)
4. [Step 1: OS と SSH](#step-1-os-と-ssh)
5. [Step 2: アダプターの認識確認](#step-2-アダプターの認識確認)
6. [Step 3: mk-live のインストール](#step-3-mk-live-のインストール)
7. [Step 4: RT3070 対策（ハードウェア暗号を無効化）](#step-4-rt3070-対策ハードウェア暗号を無効化)
8. [Step 5: RT3070 対策（hostapd パッチ）](#step-5-rt3070-対策hostapd-パッチ)
9. [Step 6: 映像の高速化（video_worker パッチ＋GPU）](#step-6-映像の高速化video_worker-パッチgpu)
10. [Step 7: カートのペアリング](#step-7-カートのペアリング)
11. [Step 8: 操作](#step-8-操作)
12. [トラブルシューティング](#トラブルシューティング)
13. [うまくいかなかった方法](#うまくいかなかった方法)
14. [元に戻す方法](#元に戻す方法)
15. [付録: 変更ファイル一覧](#付録-変更ファイル一覧)

---

## 1. 結果

| 項目 | 結果 |
|---|---|
| ペアリング（QR） | ✅ |
| 操作（キーボード／ゲームパッド／タッチ） | ✅ |
| テレメトリ（姿勢・バッテリー・電波） | ✅ |
| 映像 | ✅ **720p（1280×720）・約 30fps・体感 0.5 秒以下** |
| Pi の CPU（映像処理） | GStreamer のプロセスで約 37% |

映像の改善の経過（Pi 3B、ブラウザは MJPEG 表示）:

| 段階 | 映像 | 遅延（体感） |
|---|---|---|
| インストール直後 | 出ない（デコードの同期が取れない） | - |
| video_worker の処理を高速化 | 約 19fps | 2〜3 秒 |
| 640×360 に縮小 | 約 25fps | 約 1 秒 |
| **GPU パイプライン（GStreamer）＋ 720p** | **約 30fps** | **0.5 秒以下** |

---

## 2. 必要なもの

| もの | 備考 |
|---|---|
| マリオカート ライブ ホームサーキットのカート | Switch とペアリング済みでも OK（[Step 7](#step-7-カートのペアリング) を参照） |
| Raspberry Pi 3 Model B | 内蔵 Wi-Fi は自宅 LAN への接続用に使う |
| **BUFFALO WLI-UC-GNM** | USB ID `0411:01a2`、チップ Ralink RT3070、ドライバ `rt2800usb`。2.4GHz、技適あり |
| microSD（16GB 以上） | Raspberry Pi OS 64-bit（bookworm） |
| 操作用の PC／スマホ | ブラウザ（Chrome で確認） |

> ⚠ **Pi の内蔵 Wi-Fi（BCM43430 / brcmfmac）はカート用の AP には使えません。** カートとの通信には Nintendo 独自の Vendor IE（`00:22:aa`）が必要ですが、ファームウェアがこれを拒否します（`brcmf_vif_set_mgmt_ie: vndr ie set error : -52`）。Pi 4 / Pi 5 / Zero 2 W の内蔵 Wi-Fi も同じ理由で使えません。

---

## 3. 全体の流れ

```text
カート ──Wi-Fi(ch 1/6/11)──▶ WLI-UC-GNM（kartap0, AP）
                                 │
                 Raspberry Pi 3B ├─ openkart-hostapd（AP・固定 CCMP キー）
                                 ├─ mk-live-openkart（ペアリング・制御・映像/テレメトリ転送）
                                 ├─ mk-live-video（H.264 → GPU で JPEG 変換 → MJPEG 配信 :9001）
                                 └─ mk-live-web（ブラウザのコックピット :9000）
                                 │
                 内蔵 Wi-Fi（wlan0）── 自宅 LAN ── PC／スマホのブラウザ
```

---

## Step 1: OS と SSH

1. Raspberry Pi Imager で **Raspberry Pi OS（64-bit, bookworm）** を書き込みます。SSH を有効にし、ユーザー名とパスワードを決め、内蔵 Wi-Fi の接続先（自宅の SSID）も設定しておきます。
2. 起動したら、Mac / PC から SSH 鍵を登録しておくと楽です。

```bash
# Mac に鍵がなければ作る
ls ~/.ssh/id_ed25519.pub || ssh-keygen -t ed25519
# Pi に登録（<user> は Pi のユーザー名、<pi-ip> は Pi の IP アドレス）
ssh-copy-id <user>@<pi-ip>
```

> 💡 Pi の IP アドレスは DHCP で変わることがあります。ルーターで固定割り当てにしておくのがおすすめです。

---

## Step 2: アダプターの認識確認

WLI-UC-GNM を Pi に挿して確認します。

```bash
lsusb | grep -i -E "buffalo|ralink"
/usr/sbin/iw dev
/usr/sbin/iw list | grep -E "Wiphy|\* AP$"
dmesg | grep -iE "rt2800|rt3070|rt2870"
```

期待する出力:

```text
ID 0411:01a2 BUFFALO INC. ... WLI-UC-GNM Wireless LAN Adapter [Ralink RT8070]
ieee80211 phy1: rt2x00_set_rt: Info - RT chipset 3070, rev 0201 detected
ieee80211 phy1: rt2x00lib_request_firmware: Info - Loading firmware file 'rt2870.bin'
```

- 新しいインターフェース（例: `wlan1`）と、その phy に `* AP` が出れば OK です。
- `0bda:xxxx`（Realtek）が出る場合は別のチップなので、この手順は使えません。

---

## Step 3: mk-live のインストール

```bash
sudo apt update && sudo apt install -y git
git clone https://github.com/xmrius/mk-live.git
cd mk-live
# 内蔵 Wi-Fi（wlan0）を自宅 LAN 用に残し、USB アダプター（wlan1）だけを AP にする
sudo MK_WIFI_IFACE=wlan1 bash install/install.sh
sudo mkdir -p /var/lib/misc && sudo touch /var/lib/misc/udhcpd.leases
```

- インストーラーが `wlan1` を `kartap0` という名前に変え（MAC アドレスで固定）、3 つのサービスを登録します。
- Pi 3B は RAM が 1GB なので、`hostapd` のビルドでメモリが足りなくなる場合は、`install/install.sh` の `make -j"$(nproc)"` を `-j2` に変えてください。

確認:

```bash
systemctl is-active mk-live-openkart mk-live-video mk-live-web   # active ×3
curl -s http://127.0.0.1:8181/v1/state                           # {"state": "RUNNING"}
/usr/sbin/iw dev kartap0 info                                     # type AP
```

---

## Step 4: RT3070 対策（ハードウェア暗号を無効化）

カートとの通信では、WPA のハンドシェイクを使わず、**固定の CCMP キー**を直接ドライバに設定します（OpenKart のパッチ済み hostapd の `static_ccmp_key`）。RT3070 のハードウェア暗号はこの使い方とうまくかみ合わないようで、カートから届くデータが上位に上がってきませんでした。そこで mac80211 のソフトウェア暗号を使うようにします。

```bash
echo "options rt2800usb nohwcrypt=1" | sudo tee /etc/modprobe.d/mk-live-rt2800usb.conf
sudo systemctl stop mk-live-openkart mk-live-video mk-live-web
sudo modprobe -r rt2800usb && sudo modprobe rt2800usb
cat /sys/module/rt2800usb/parameters/nohwcrypt   # Y
sudo udevadm trigger --action=add /sys/class/net/kartap0
sudo systemctl start mk-live-openkart mk-live-video mk-live-web
```

> ℹ️ ハードウェア暗号のままだと、カートは AP に接続するものの、データが流れずペアリングが終わりませんでした（受信 550 パケット / 送信 2 パケット）。この設定だけでどこまで直るかは単独で検証していません。Step 5 と合わせて入れることを推奨します。

---

## Step 5: RT3070 対策（hostapd パッチ）

`rt2800usb` は、送信したフレームに ACK が返ったかどうか（TX status）の報告が不安定です。hostapd は「Association Response に ACK が返ってこなかった」と判断すると、2 秒後にカートを切断します。

```text
kartap0: STA 70:2c:09:xx:xx:xx IEEE 802.11: association OK (aid 1)
kartap0: STA 70:2c:09:xx:xx:xx IEEE 802.11: did not acknowledge association response
nl80211: sta_remove -> DEL_STATION kartap0 70:2c:09:xx:xx:xx --> 0 (Success)
```

困るのは、固定 CCMP キーをカートに設定する処理が、この ACK チェックの**後ろ**にあることです。そのため、切断されるとキーも設定されません。そこで、ACK が届かなくても切断しないようにパッチを当てます（パッチファイル: [`patches/hostapd-ignore-assoc-ack.diff`](patches/hostapd-ignore-assoc-ack.diff)）。

```diff
 	if (!ok) {
 		hostapd_logger(hapd, mgmt->da, HOSTAPD_MODULE_IEEE80211,
 			       HOSTAPD_LEVEL_DEBUG,
-			       "did not acknowledge association response");
-		sta->flags &= ~WLAN_STA_ASSOC_REQ_OK;
-		/* The STA is added only in case of SUCCESS */
-		if (status == WLAN_STATUS_SUCCESS)
-			hostapd_drv_sta_remove(hapd, sta->addr);
-
-		return;
+			       "did not acknowledge association response (ignored: rt2800usb TX status unreliable)");
+		/* mk-live/RT3070: TX status is unreliable, keep the STA */
 	}
```

ビルドとインストール。インストーラーがビルドした hostapd のソースを使い、元のバイナリは残したまま別名で入れます。

```bash
cd /opt/mk-live/src/hostapd/hostap
sudo cp -n src/ap/ieee802_11.c src/ap/ieee802_11.c.orig
sudo patch -p1 < ~/hostapd-ignore-assoc-ack.diff        # パッチファイルを Pi に置いておく
cd hostapd && sudo make -j2
sudo install -m 755 hostapd /usr/local/sbin/openkart-hostapd-noack

# OpenKart が使う hostapd を差し替える
sudo cp -n /etc/openkart.conf /etc/openkart.conf.bak
sudo sed -i "s#^hostapd_path = .*#hostapd_path = /usr/local/sbin/openkart-hostapd-noack#" /etc/openkart.conf
sudo systemctl restart mk-live-openkart
```

> ℹ️ 最後にペアリングが成功したときは、このメッセージは出ていませんでした。毎回ではなく**ときどき起きる**現象です。安定させるために入れておくことを推奨します。

---

## Step 6: 映像の高速化（video_worker パッチ＋GPU）

インストールしたままの状態では、Pi 3B では**映像が出ません**。原因は 3 つありました。

| 原因 | 症状 | 対策 |
|---|---|---|
| `_nal_units()` が Python で 1 バイトずつ走査している | CPU が 100% を超え、UDP を大量に取りこぼす → IDR フレームが揃わない | `bytes.find` を使って書き換え（**約 600 倍速**。元の処理と同じ結果になることを 40 万ケースでテスト済み） |
| ffmpeg への書き込みタイムアウトが 1 秒に固定されている | Pi 3B では ffmpeg の起動に 1 秒以上かかり、再起動ループになる | 環境変数で変更できるようにし、5 秒に設定 |
| ソフトウェアでの H.264 デコードが追いつかない | 4 スレッドでも最大約 19fps（カートは 25〜30fps）→ 処理待ちが溜まって遅延 1〜3 秒 | **GStreamer で GPU パイプライン**（デコード → JPEG 変換をすべて GPU） |

### 6-1. パッチを当てる

パッチファイル: [`patches/video_worker-pi3b.diff`](patches/video_worker-pi3b.diff)（mk-live リポジトリの `src/mk_live/video_worker.py` に対するもの）

```bash
cd ~/mk-live
git apply ~/video_worker-pi3b.diff                       # パッチファイルを Pi に置いておく
sudo cp -n /opt/mk-live/app/video_worker.py /opt/mk-live/app/video_worker.py.bak
sudo install -m 0644 src/mk_live/video_worker.py /opt/mk-live/app/
```

パッチで追加される環境変数:

| 変数 | 既定値 | 内容 |
|---|---|---|
| `KART_VIDEO_GST` | `0` | `1` で ffmpeg の代わりに GStreamer の GPU パイプラインを使う |
| `KART_VIDEO_GST_SIZE` | `640x360` | 出力サイズ。`1280x720`（または `native`）のときは縮小の段を省いて直結する |
| `KART_VIDEO_GST_JPEG_QUALITY` | `75` | JPEG 品質（Pi 3B のハードウェアエンコーダーでは効いていない模様） |
| `KART_VIDEO_FFMPEG_STDIN_TIMEOUT` | `1.0` | ffmpeg / GStreamer への書き込みタイムアウト（秒） |
| `KART_VIDEO_SCALE` | なし | （ffmpeg 使用時）出力の縮小。例 `640:360` |
| `KART_VIDEO_FFMPEG_DECODER` | なし | （ffmpeg 使用時）デコーダーの指定 |
| `KART_VIDEO_FFMPEG_INPUT_ARGS` | なし | （ffmpeg 使用時）ffmpeg の追加入力オプション |

### 6-2. GStreamer とデバイスの権限

```bash
sudo apt install -y gstreamer1.0-tools          # gstreamer1.0-plugins-good（v4l2）は入っているはず
sudo usermod -aG video mklive                   # GPU のコーデック（/dev/video10, 11, 31 など）を使うため
gst-inspect-1.0 | grep -E "v4l2h264dec|v4l2jpegenc|v4l2convert"
```

使う GPU の機能（`bcm2835-codec`）:

| デバイス | 役割 |
|---|---|
| `/dev/video10` | H.264 デコーダー（`v4l2h264dec`） |
| `/dev/video12` | ISP、拡大縮小（`v4l2convert`）。720p では使わない |
| `/dev/video31` | JPEG エンコーダー（`v4l2jpegenc`） |

### 6-3. 設定（`/opt/mk-live/mk-live.env` に追記）

```bash
sudo cp -n /opt/mk-live/mk-live.env /opt/mk-live/mk-live.env.bak
sudo tee -a /opt/mk-live/mk-live.env <<'EOF'
# --- Pi 3B tuning ---
KART_VIDEO_WS_TRANSCODE=0
KART_VIDEO_FFMPEG_STDIN_TIMEOUT=5
KART_VIDEO_GST=1
KART_VIDEO_GST_SIZE=1280x720
EOF
sudo systemctl restart mk-live-video
```

- `KART_VIDEO_WS_TRANSCODE=0`: WebCodecs 用の x264 再エンコードを止めます。Pi 3B では 1 フレームに約 110ms かかり、CPU を食い潰すためです。
- 720p で重いときは `KART_VIDEO_GST_SIZE=640x360` にします。

実際に動くパイプライン（720p）:

```text
gst-launch-1.0 -q fdsrc fd=0 ! h264parse ! v4l2h264dec ! v4l2jpegenc ! fdsink fd=1 sync=false
```

下 80 ラインのクロップ（1280×800 → 1280×720）は CPU ではやりません。mk-live に元からある `patch_sps_for_browser()` で SPS のクロップ情報を書き換え、デコーダー自身に 720p で出力させています。

### 6-4. 確認

```bash
curl -s http://127.0.0.1:9001/status | python3 -c "import json,sys; d=json.load(sys.stdin); print({k:d.get(k) for k in ('decoder_synced','jpeg_out','ffmpeg_restarts','ffmpeg_backlog_frames')}, 'lost', d['packet_loss']['lost_packets'])"
pgrep -a gst-launch
```

目安: `decoder_synced: True`、`jpeg_out` が毎秒 30 ずつ増える、`ffmpeg_backlog_frames` が 2〜4、`lost_packets` がほとんど増えない。

ベンチマーク（カートの 1280×720 H.264、335 フレーム、起動時間込み）:

| 方式 | 処理速度 |
|---|---|
| ffmpeg ソフトウェアデコードのみ（4 スレッド） | 19 fps |
| ffmpeg ソフトウェア ＋ 640×360 ＋ MJPEG | 13 fps |
| ffmpeg `h264_v4l2m2m` ＋ 縮小 ＋ MJPEG | 5 fps（GPU のバッファを CPU で読むのが遅い） |
| GStreamer: デコード → ISP で 640×360 → HW JPEG | 27 fps |
| GStreamer: デコード → ISP で 1280×720 → HW JPEG | 16 fps |
| **GStreamer: デコード → HW JPEG（720p 直結）** | **33 fps** |

---

## Step 7: カートのペアリング

1. PC／スマホのブラウザで **`http://<pi-ip>:9000`** を開きます。
2. **Pair kart** → **Show QR code** を押します。
3. カートの USB ケーブルを抜き、電源を入れます。
4. ランプを見て、状態に合わせて操作します。

| ランプ（赤＝ブレーキ / 青＝電源） | 意味 | やること |
|---|---|---|
| 赤だけ点滅 | 起動中 | 待つ |
| **青だけ点滅** | **以前の Switch を探している**（QR は読まない） | **約 2 分待ってから電源ボタンを 1 回押す** |
| **赤＋青が点滅** | **ペアリング待ち（QR 読み取り）** | カメラを QR の **10〜20cm 前**に向ける |
| 青が点灯 | 接続済み | 完了 |

> ⚠ **ここが一番つまずいたところです。** Switch とペアリングしたことのあるカートは、電源を入れると「青だけ点滅」のまま Switch を探し続け、QR コードを読みません（Pi で電波を見ると、カートが Switch の SSID `Gri-...` だけを探しているのがわかります）。「青点滅のまま約 2 分待ってから電源ボタンを 1 回押す」と赤＋青の点滅に変わり、QR を読むようになります。

5. 接続が完了すると、コックピットが自動で操縦画面に切り替わります。
6. ペアリングの鍵は `/etc/openkart.conf` に保存されるので、次からは電源を入れるだけで自動で接続します（Switch とペアリングし直した場合は、もう一度この手順が必要です）。

---

## Step 8: 操作

コックピットのページを**一度クリック**してから操作します（キー入力をページに向けるため）。

| 操作 | キーボード | ゲームパッド |
|---|---|---|
| アクセル | ↑ / W | R2 |
| バック | ↓ / S | L2 |
| ハンドル | ← → / A D | 左スティック |
| ブースト | Shift | |
| ブレーキ | Space | R1 |
| 全画面 | F | |

- 映像は **MJPEG モード**で表示されます（Pi 3B では WebCodecs は使えません。[うまくいかなかった方法](#うまくいかなかった方法) を参照）。
- SSH トンネルは不要です。`http://<pi-ip>:9000` に直接アクセスします。

---

## トラブルシューティング

### ログを見る

```bash
journalctl -u mk-live-openkart -u mk-live-video -u mk-live-web -f
journalctl -t hostapd -f                     # カートの接続・切断
sudo /usr/sbin/iw dev kartap0 station dump   # 接続中のカートと送受信パケット数
curl -s http://127.0.0.1:8181/v1/devices     # ペアリング済みで接続中のカート
```

### 症状と対策

| 症状 | 原因・対策 |
|---|---|
| QR にかざしても反応しない | カートが「青だけ点滅」になっている → [Step 7](#step-7-カートのペアリング)（約 2 分待って電源ボタン） |
| カートが接続後 2 秒で切れる（`did not acknowledge association response`） | [Step 5](#step-5-rt3070-対策hostapd-パッチ) の hostapd パッチ |
| 接続したのにペアリングが終わらない（受信だけ増えて送信がほぼ 0） | [Step 4](#step-4-rt3070-対策ハードウェア暗号を無効化) の `nohwcrypt=1` |
| 姿勢は出るのに映像が出ない | [Step 6](#step-6-映像の高速化video_worker-パッチgpu)。`ss -uln \| grep 19001` の受信キューが満杯なら、映像ワーカーの処理が追いついていない |
| コックピットに `Cannot connect to host 127.0.0.1:8181` | `mk-live-openkart` が停止している → 下の「サービスが起動待ちで止まる」 |
| 映像の遅延が大きい | `KART_VIDEO_GST=1` になっているか、`pgrep -a gst-launch` で GStreamer が動いているか確認 |

### サービスが起動待ちで止まる（`systemctl start` が終わらない）

`mk-live-openkart` は `kartap0` のデバイス（systemd の device unit）に `BindsTo` しています。`kartap0` と同じ phy に monitor インターフェースを追加・削除したり、ドライバを読み込み直したりすると device unit が外れ、サービスが停止したり、起動待ちのまま止まったりします。

```bash
systemctl list-jobs                                    # sys-subsystem-net-devices-kartap0.device が running のまま
sudo udevadm trigger --action=add /sys/class/net/kartap0
sudo systemctl start mk-live-openkart
```

### ハマりどころ

- `pkill -f "<文字列>"` を `ssh '...'` の中で使うと、ssh のコマンドライン自体にもその文字列が含まれるので、**自分の SSH セッションまで kill されます**。`pgrep -a` で PID を確かめてから `kill <PID>` を使ってください。
- 内蔵 Wi-Fi（brcmfmac）は、ときどき `brcmf_sdio_read_control ... failed: -5` が出て不安定になります。作業中に SSH が切れやすい場合は、有線 LAN を使ってください。
- Pi 3B の USB（dwc_otg）で `WARN::dwc_otg_hcd_urb_dequeue: Timed out waiting for FSM NP transfer` が出ることがあります。今回は実害はありませんでした。

---

## うまくいかなかった方法

| 方法 | 結果 |
|---|---|
| Pi 内蔵 Wi-Fi（BCM43430）で AP | Vendor IE が拒否される（`vndr ie set error : -52`）。設定では回避できない |
| WebCodecs（SSH トンネルで `localhost:9000`）＋ `KART_VIDEO_WS_TRANSCODE=0` | カートの生の H.264 はブラウザでデコードエラーになり、MJPEG に自動で戻る |
| WebCodecs ＋ `KART_VIDEO_WS_TRANSCODE=1`（mk-live の既定） | Pi 3B では 1 フレームに約 110ms（デコード 47ms ＋ x264 64ms）かかり、最大約 9fps。CPU も埋まる |
| ffmpeg ＋ `h264_v4l2m2m`（GPU デコーダー） | デコードは 114fps 出るが、GPU のバッファを CPU で読む縮小・JPEG 変換が 5fps しか出ない。そのままだとタイムスタンプが壊れて出力が 0 枚になる（`-fps_mode passthrough` で出るようにはなる） |
| GStreamer で 720p でも `v4l2convert` を通す | 16fps（直結すれば 33fps） |
| 調査用に `kartap0` と同じ phy へ monitor インターフェースを追加 | カートが接続まで進まなくなることがあり、サービスも止まる。調査が終わったら削除する |

---

## 元に戻す方法

```bash
# 映像: ffmpeg（ソフトウェア）に戻す
sudo sed -i '/^KART_VIDEO_GST/d' /opt/mk-live/mk-live.env && sudo systemctl restart mk-live-video
# 映像: video_worker を元に戻す
sudo cp /opt/mk-live/app/video_worker.py.bak /opt/mk-live/app/video_worker.py && sudo systemctl restart mk-live-video
# hostapd を元に戻す
sudo cp /etc/openkart.conf.bak /etc/openkart.conf && sudo systemctl restart mk-live-openkart
# nohwcrypt を元に戻す（再起動後に反映）
sudo rm /etc/modprobe.d/mk-live-rt2800usb.conf
# mk-live ごと削除
cd ~/mk-live && sudo bash install/uninstall.sh          # ペアリング鍵は残す
cd ~/mk-live && sudo bash install/uninstall.sh --purge  # すべて削除
```

> ⚠ mk-live を**再インストール・更新**すると、`/opt/mk-live/app/video_worker.py` が上書きされ、パッチが消えます（`mk-live.env` の設定は残りますが、パッチがないと効きません）。その場合は [Step 6-1](#6-1-パッチを当てる) をやり直してください。

---

## 付録: 変更ファイル一覧

| ファイル | 変更内容 |
|---|---|
| `/etc/modprobe.d/mk-live-rt2800usb.conf` | 新規: `options rt2800usb nohwcrypt=1` |
| `/usr/local/sbin/openkart-hostapd-noack` | 新規: ACK が届かなくても切断しないパッチ版 hostapd |
| `/opt/mk-live/src/hostapd/hostap/src/ap/ieee802_11.c` | パッチ適用（元は `.orig`） |
| `/etc/openkart.conf` | `hostapd_path` を `openkart-hostapd-noack` に変更 |
| `/opt/mk-live/app/video_worker.py` | `patches/video_worker-pi3b.diff` を適用 |
| `/opt/mk-live/mk-live.env` | `KART_VIDEO_WS_TRANSCODE=0` / `KART_VIDEO_FFMPEG_STDIN_TIMEOUT=5` / `KART_VIDEO_GST=1` / `KART_VIDEO_GST_SIZE=1280x720` を追記 |
| パッケージ | `gstreamer1.0-tools` を追加 |
| ユーザー | `mklive` を `video` グループに追加 |

### 同じフォルダのパッチファイル

- [`patches/hostapd-ignore-assoc-ack.diff`](patches/hostapd-ignore-assoc-ack.diff): OpenKart の hostapd（v2.9 ＋ `static_ccmp_key`）用。`patch -p1` で適用
- [`patches/video_worker-pi3b.diff`](patches/video_worker-pi3b.diff): mk-live の `src/mk_live/video_worker.py` 用。`git apply` で適用

---

## 参考リンク

- [xmrius/mk-live](https://github.com/xmrius/mk-live)
- [OpenKart-SDK/openkart](https://github.com/OpenKart-SDK/openkart) / [OpenKart-SDK/hostapd](https://github.com/OpenKart-SDK/hostapd)
- [SwitchBrew Wiki - Mario Kart Live: Home Circuit](https://switchbrew.org/wiki/Mario_Kart_Live:_Home_Circuit)
- [任天堂サポート: カートのランプの意味](https://en-americas-support.nintendo.com/app/answers/detail/a_id/53132/p/1122)
- [任天堂サポート: カートと Switch の接続](https://www.nintendo.com/au/support/articles/how-to-connect-the-kart-to-nintendo-switch/)
