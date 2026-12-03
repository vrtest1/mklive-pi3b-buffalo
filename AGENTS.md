# AGENTS.md: instructions for AI coding agents

You are helping a user run **Mario Kart Live: Home Circuit without a Switch** with
[mk-live](https://github.com/xmrius/mk-live) on a **Raspberry Pi 3B** and a
**BUFFALO WLI-UC-GNM (Ralink RT3070, `rt2800usb`)** USB Wi-Fi stick.
The human-readable guide is [SETUP_Pi3B_BUFFALO.md](SETUP_Pi3B_BUFFALO.md) (Japanese). This file is
the same procedure, written as an execution checklist for an agent.

Talk to the user in their language. The original users were Japanese speakers.

---

## 0. Ground rules

- **Work over SSH from the user's computer.** Ask for the Pi's user name and IP address (or hostname) up front.
  Use key auth. If none exists, have the user run `ssh-keygen` / `ssh-copy-id` themselves.
  Never ask for passwords in chat if you can avoid it.
- **Verify each step before you move on.** Every step below has a `Verify` block. If it fails, stop
  and diagnose (see §9). Do not continue on a broken base.
- **Back up before you edit** any system file (`cp -n file file.bak`). Tell the user what you changed.
- **The user does the physical and account steps** (§1). Tell them exactly what to do, then wait.
- **The kart moves physically.** Never send drive commands unless the user explicitly asks for it and
  confirms the area is clear (pets, people, stairs). Keep throttle low (|t| ≤ 70) for tests.

### Commands that bit us before (avoid)

| Don't | Why | Do instead |
|---|---|---|
| `ssh host 'pkill -f "<pattern>"'` | The ssh session's own command line contains the pattern, so you kill your own shell (exit 255) | `pgrep -a <name>`, then `kill <PID>` |
| Heredoc Python with single quotes inside `ssh host '...'` | The outer quoting breaks and the script is silently mangled | Write the script to a local file, `scp` it, then run it |
| Add or delete a monitor interface on the same phy as `kartap0`, or reload `rt2800usb` while the services run | The systemd device unit drops: `mk-live-openkart` stops or hangs in "start waiting" | Avoid it. To recover, see §9 |
| Leave `hostapd -dd` writing to a pipe nobody reads | openkartd stops reading stdout after `AP-ENABLED`; the pipe fills and hostapd blocks | Log to a file, or don't use `-dd` in production |

---

## 1. Steps only the human can do

1. Flash **Raspberry Pi OS 64-bit (bookworm)** with SSH enabled and home Wi-Fi configured on the built-in `wlan0`.
2. Plug the WLI-UC-GNM into the Pi.
3. **Pairing (§7):** power the kart, watch its LEDs, press its power button, and hold the camera in front of the QR code.
4. Any browser or device login (GitHub, etc.).

---

## 2. Check the adapter

```bash
lsusb | grep -iE "buffalo|ralink"
/usr/sbin/iw dev
/usr/sbin/iw list | grep -E "Wiphy|\* AP$"
dmesg | grep -iE "rt2800|rt3070|rt2870"
```

**Verify:** `0411:01a2`, "RT chipset 3070", a new interface (usually `wlan1`) whose phy lists `* AP`.
If the USB ID is `0bda:*` (Realtek), the stick is a different chip and this guide does not apply.

Do **not** use the built-in Wi-Fi (brcmfmac) as the kart AP. Its firmware rejects the Nintendo vendor IE
(`brcmf_vif_set_mgmt_ie: vndr ie set error : -52`).

---

## 3. Install mk-live

```bash
sudo apt update && sudo apt install -y git
git clone https://github.com/xmrius/mk-live.git ~/mk-live
cd ~/mk-live
sudo MK_WIFI_IFACE=wlan1 bash install/install.sh      # keep wlan0 for the home LAN
sudo mkdir -p /var/lib/misc && sudo touch /var/lib/misc/udhcpd.leases
```

The Pi 3B has 1 GB RAM. If the hostapd build runs out of memory, change `make -j"$(nproc)"` to `-j2` in
`install/install.sh` and rerun.

**Verify:**
```bash
systemctl is-active mk-live-openkart mk-live-video mk-live-web   # active x3
curl -s http://127.0.0.1:8181/v1/state                           # {"state": "RUNNING"}
/usr/sbin/iw dev kartap0 info | grep -E "type|channel"           # type AP
```

Note the mk-live commit (`git -C ~/mk-live log -1 --format=%h`). The patches were made against `d8cc8cd`.
If upstream changed, `git apply --check` (§6) tells you whether the patch still applies.

---

## 4. RT3070 fix 1: software crypto

```bash
echo "options rt2800usb nohwcrypt=1" | sudo tee /etc/modprobe.d/mk-live-rt2800usb.conf
sudo systemctl stop mk-live-openkart mk-live-video mk-live-web
sudo modprobe -r rt2800usb && sudo modprobe rt2800usb
sudo udevadm trigger --action=add /sys/class/net/kartap0
sudo systemctl start mk-live-openkart mk-live-video mk-live-web
```

**Verify:** `cat /sys/module/rt2800usb/parameters/nohwcrypt` prints `Y`, and the §3 checks pass again.

---

## 5. RT3070 fix 2: hostapd keeps the station without an association ACK

rt2800usb TX status is unreliable. hostapd logs `did not acknowledge association response`, removes the
kart, and never installs the static CCMP key. That key install sits *after* the ACK check in
`handle_assoc_cb()`.

```bash
# copy patches/hostapd-ignore-assoc-ack.diff to the Pi first (scp)
cd /opt/mk-live/src/hostapd/hostap
sudo cp -n src/ap/ieee802_11.c src/ap/ieee802_11.c.orig
sudo patch -p1 --dry-run < ~/hostapd-ignore-assoc-ack.diff && sudo patch -p1 < ~/hostapd-ignore-assoc-ack.diff
cd hostapd && sudo make -j2
sudo install -m 755 hostapd /usr/local/sbin/openkart-hostapd-noack
sudo cp -n /etc/openkart.conf /etc/openkart.conf.bak
sudo sed -i "s#^hostapd_path = .*#hostapd_path = /usr/local/sbin/openkart-hostapd-noack#" /etc/openkart.conf
sudo systemctl restart mk-live-openkart
```

**Verify:** `sudo grep hostapd_path /etc/openkart.conf`, `pgrep -a openkart-hostapd`, and `/v1/state` is `RUNNING`.

---

## 6. Video fix for the Pi 3B (required, or no picture)

Stock mk-live on a Pi 3B shows telemetry but **no video**:
- `_nal_units()` scans byte by byte in Python, uses over 100% CPU, and drops UDP, so IDR frames never complete.
- A 1 s ffmpeg stdin timeout causes an endless restart loop, because ffmpeg needs more than 1 s to start.
- Software H.264 decode tops out around 19 fps.

The patch fixes the first two and adds a GStreamer GPU pipeline (`v4l2h264dec ! v4l2jpegenc`).

```bash
# copy patches/video_worker-pi3b.diff to the Pi first (scp)
cd ~/mk-live
git apply --check ~/video_worker-pi3b.diff && git apply ~/video_worker-pi3b.diff
sudo cp -n /opt/mk-live/app/video_worker.py /opt/mk-live/app/video_worker.py.bak
sudo install -m 0644 src/mk_live/video_worker.py /opt/mk-live/app/
sudo apt install -y gstreamer1.0-tools        # gstreamer1.0-plugins-good (v4l2) is usually preinstalled
sudo usermod -aG video mklive                 # access to /dev/video10 (decode) and /dev/video31 (JPEG)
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

- `KART_VIDEO_GST_SIZE=1280x720` skips `v4l2convert` (direct decoder to JPEG, about 30 fps).
  `640x360` goes through the ISP scaler and is also fine.
- `KART_VIDEO_WS_TRANSCODE=0` is important. The default x264 re-encode for WebCodecs takes about 110 ms per frame on a Pi 3B.
  The Pi 3B therefore runs in **MJPEG mode**; WebCodecs is not viable there.

**Verify** (the kart must be connected and streaming; otherwise run this after §7):
```bash
curl -s http://127.0.0.1:9001/status | python3 -c "import json,sys; d=json.load(sys.stdin); print({k:d.get(k) for k in ('decoder_synced','jpeg_out','ffmpeg_restarts','ffmpeg_backlog_frames','last_error')}, 'lost', d['packet_loss']['lost_packets'])"
pgrep -a gst-launch
```
Healthy: `decoder_synced: True`, `jpeg_out` grows about 30 per second, `ffmpeg_backlog_frames` stays at 2–4,
`lost_packets` stays nearly flat, and `ffmpeg_restarts` stays small and stable.

---

## 7. Pair the kart (human + agent)

1. Tell the user to open `http://<pi>:9000` and click **Pair kart** → **Show QR code**.
2. Tell the user to unplug the kart's USB cable, power it on, and **watch the LEDs**:

| LEDs (red = brake, blue = power) | Meaning | Tell the user to |
|---|---|---|
| red blinking | booting | wait |
| **blue only blinking** | **searching for its previous Switch; it will NOT read QR codes** | **wait about 2 minutes, then press the power button once** |
| **red + blue blinking** | **pairing mode** | hold the camera 10–20 cm in front of the QR code |
| blue solid | connected | done |

   The "blue only, wait about 2 minutes, press power once" trick is the most common blocker for karts
   that were paired with a Switch before.
3. While the user does this, watch the logs:
```bash
journalctl -f -t hostapd -u mk-live-openkart | grep -v aiohttp.access
```
**Verify:** `curl -s http://127.0.0.1:8181/v1/devices` lists a device (`"kind": "Fuji"`) with an `address`, and
`/v1/state` goes from `PAIRING` back to `RUNNING`. Then run the §6 video check.

The pairing key is stored in `/etc/openkart.conf`. Later sessions reconnect automatically on power-on.

---

## 8. Drive

- Browser: `http://<pi>:9000` (or `http://raspberrypi.local:9000`). Click the page once. ↑/W throttle, ↓/S reverse,
  ←→ steer, Space brake, Shift boost. Gamepads work too.
- Phone: invisible sticks. Drag horizontally on the **left half** to steer, and vertically on the **right half** for throttle.
- Programmatic control (only when the user asks, and only after the safety confirmation in §0):
  WebSocket `ws://<pi>:9000/ws`, JSON `{"t": throttle, "s": steering, "b": brake}`, range -128..127,
  `s > 0` = right. Resend every 100 ms. A 0.6 s deadman stops the kart. Example: [tools/drive_once.py](tools/drive_once.py).
- Camera frame: `http://<pi>:9000/worker/latest.jpg`.

---

## 9. Diagnostics

| Symptom | Check | Fix |
|---|---|---|
| Kart ignores the QR code | `iw` station dump is empty; the kart only probes for its old Switch SSID | §7 LED trick |
| Kart drops about 2 s after association | `did not acknowledge association response` in hostapd logs | §5 |
| Associated, but pairing never finishes (rx grows, tx about 0) | `sudo /usr/sbin/iw dev kartap0 station dump` | §4 |
| Telemetry works, but no video | `ss -uln \| grep 19001` shows a full receive queue; `/status` shows `decoder_synced: False` | §6 |
| `ffmpeg stdin: TimeoutError` with restarts climbing | `/status` `last_error` | §6 (`KART_VIDEO_FFMPEG_STDIN_TIMEOUT=5`, or use GST) |
| Cockpit: `Cannot connect to host 127.0.0.1:8181` | `systemctl is-active mk-live-openkart`; `systemctl list-jobs` | recovery below |

Recovery when `mk-live-openkart` is stopped or stuck "waiting" on `sys-subsystem-net-devices-kartap0.device`:
```bash
sudo udevadm trigger --action=add /sys/class/net/kartap0
sudo systemctl start mk-live-openkart
```

Useful logs: `journalctl -u mk-live-openkart -u mk-live-video -u mk-live-web -f`, `journalctl -t hostapd -f`,
`dmesg | tail`. The harmless noise includes `dwc_otg ... Timed out` and occasional `brcmf_sdio ... -5` on wlan0.

---

## 10. Things that were tried and did NOT work (don't repeat)

- Using the built-in Wi-Fi (Pi 3B/4/5/Zero 2 W) as the AP: the vendor IE is rejected.
- WebCodecs without the transcode: the browser gets decode errors and falls back to MJPEG. With the transcode, a Pi 3B manages about 9 fps.
- ffmpeg `-c:v h264_v4l2m2m`: decoding alone reaches 114 fps, but any CPU work on the v4l2 output buffers (scaling,
  MJPEG) drops to about 5 fps. Without `-fps_mode passthrough` it outputs nothing at all. Use the GStreamer path instead.
- GStreamer at 720p through `v4l2convert`: 16 fps. Use the direct path instead.
- `v4l2jpegenc extra-controls=c,compression_quality=…`: appears to have no effect (frames are about 40 KB).

---

## 11. Rollback

```bash
sudo sed -i '/^KART_VIDEO_GST/d' /opt/mk-live/mk-live.env && sudo systemctl restart mk-live-video   # back to ffmpeg
sudo cp /opt/mk-live/app/video_worker.py.bak /opt/mk-live/app/video_worker.py && sudo systemctl restart mk-live-video
sudo cp /etc/openkart.conf.bak /etc/openkart.conf && sudo systemctl restart mk-live-openkart
sudo rm /etc/modprobe.d/mk-live-rt2800usb.conf                                                   # takes effect after reboot
```

Reinstalling or updating mk-live overwrites `/opt/mk-live/app/video_worker.py`. Re-apply §6 afterwards.

## Tested with

Raspberry Pi 3B · Raspberry Pi OS bookworm 64-bit · kernel 6.12.20+rpt-rpi-v8 · mk-live `d8cc8cd` ·
WLI-UC-GNM `0411:01a2` · kart firmware system 2.4.
