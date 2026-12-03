# mklive-pi3b-buffalo

**マリオカート ライブ ホームサーキットを Switch なしで動かす**: Raspberry Pi 3B ＋ BUFFALO WLI-UC-GNM（Ralink RT3070）での実例とパッチ集です。

[xmrius/mk-live](https://github.com/xmrius/mk-live)（OpenKart SDK）を、mk-live で動作確認されていない **RT3070 の USB Wi-Fi** と **Raspberry Pi 3B** で動かしました。ペアリング、操作（キーボード／ゲームパッド／スマホのタッチ）、**720p・約 30fps・遅延 0.5 秒以下の映像**まで動いています。

👉 **手順はこちら: [SETUP_Pi3B_BUFFALO.md](SETUP_Pi3B_BUFFALO.md)**

🤖 **AI エージェント（Claude Code など）に任せる場合:** 「このリポジトリの [AGENTS.md](AGENTS.md) に従ってセットアップして」と頼んでください。ペアリングなど人がやる作業は、エージェントが案内します。

## ポイント

| 問題 | 対策 |
|---|---|
| RT3070 では、カートが接続してもデータが流れない | `rt2800usb nohwcrypt=1`（ソフトウェア CCMP） |
| `did not acknowledge association response` で 2 秒後に切断され、固定 CCMP キーが設定されない | hostapd パッチ（[`patches/hostapd-ignore-assoc-ack.diff`](patches/hostapd-ignore-assoc-ack.diff)） |
| Switch とペアリング済みのカートが QR を読まない（青だけ点滅） | **青点滅のまま約 2 分待ってから電源ボタンを 1 回押す** → 赤＋青の点滅（ペアリングモード） |
| Pi 3B では映像が出ない／遅延が 2〜3 秒 | `video_worker.py` のパッチ（[`patches/video_worker-pi3b.diff`](patches/video_worker-pi3b.diff)）: NAL 走査の高速化（約 600 倍）＋ **GStreamer で H.264 デコードと JPEG 変換を GPU で処理** |

## 結果

| 段階 | 映像 | 遅延（体感） |
|---|---|---|
| mk-live インストール直後（Pi 3B） | 出ない | - |
| NAL 走査の高速化 | 約 19fps | 2〜3 秒 |
| **GStreamer の GPU パイプライン（720p）** | **約 30fps** | **0.5 秒以下** |

## 構成

```text
patches/
  hostapd-ignore-assoc-ack.diff   OpenKart hostapd（v2.9 + static_ccmp_key）用
  video_worker-pi3b.diff          mk-live src/mk_live/video_worker.py 用
tools/
  drive_once.py                   WebSocket でカートを動かす見本（右にハンドル＋アクセル 1 秒）
  vision_test.py                  カメラ画像をローカル VLM（Ollama）に見せて判断させる
  record_h264.py                  カートの H.264 を録画（ベンチマーク用）
  pi-off.sh                       Mac から Pi を安全にシャットダウン（停止を確認してから「抜いて OK」と表示）
Pi電源オフ.command                 Finder でダブルクリックすると pi-off.sh を実行（macOS）
SETUP_Pi3B_BUFFALO.md             セットアップ・インストールガイド（日本語）
AGENTS.md                         AI エージェント向けの実行チェックリスト（英語）
```

## 動作確認した環境

- Raspberry Pi 3 Model B / Raspberry Pi OS（Debian 12 bookworm, 64-bit）/ kernel 6.12.20+rpt-rpi-v8
- BUFFALO WLI-UC-GNM（USB ID `0411:01a2`、RT3070、`rt2800usb`）
- mk-live `d8cc8cd`（2026-09-28）
- カートのファームウェア system 2.4

## English summary

Running Mario Kart Live: Home Circuit without a Switch using [mk-live](https://github.com/xmrius/mk-live) on a **Raspberry Pi 3B** with a **BUFFALO WLI-UC-GNM (Ralink RT3070, rt2800usb)** USB Wi-Fi stick, which mk-live has not been tested with. Required fixes:

- `options rt2800usb nohwcrypt=1`, so the static CCMP key works in software.
- A hostapd patch that keeps the station when the association response appears unacknowledged. rt2800usb TX status is unreliable, and hostapd otherwise drops the kart before installing the static key.
- Karts previously paired with a Switch: wait about 2 minutes while only the blue LED blinks, then press the power button once. Red and blue then blink (pairing mode) and the kart reads the QR code.
- `video_worker.py` patch: a fast NAL start-code scan (about 600x) and an optional **GStreamer GPU pipeline** (`v4l2h264dec ! v4l2jpegenc`). The result is 720p at about 30 fps with under 0.5 s latency on a Pi 3B.

## ライセンス

- このリポジトリのドキュメントとスクリプト: MIT License（[LICENSE](LICENSE)）
- `patches/video_worker-pi3b.diff`: [mk-live](https://github.com/xmrius/mk-live)（MIT License, © xmrius）に対するパッチ
- `patches/hostapd-ignore-assoc-ack.diff`: [OpenKart-SDK/hostapd](https://github.com/OpenKart-SDK/hostapd)（hostapd, BSD License）に対するパッチ

非公式の個人プロジェクトです。任天堂とは関係ありません。カートを動かすときは、周りの安全に気をつけてください。

## 謝辞

- [xmrius/mk-live](https://github.com/xmrius/mk-live)
- [OpenKart SDK](https://github.com/OpenKart-SDK/openkart)（Sam Edwards / CFSworks）
- [SwitchBrew Wiki](https://switchbrew.org/wiki/Mario_Kart_Live:_Home_Circuit)
