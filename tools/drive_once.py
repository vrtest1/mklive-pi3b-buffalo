"""Steer right and apply ~55% throttle for 1 s, then stop.

Run ON THE PI (uses the mk-live venv for aiohttp):
  scp tools/drive_once.py <user>@raspberrypi.local:/tmp/ && ssh <user>@raspberrypi.local /opt/mk-live/venv/bin/python /tmp/drive_once.py
Protocol: ws://<pi>:9000/ws, JSON {"t": throttle, "s": steering, "b": brake}, -128..127,
s>0 = right. Commands must repeat < 0.6 s apart (deadman), else the kart stops.
"""
import asyncio, json, time, aiohttp
async def main():
    async with aiohttp.ClientSession() as s:
        async with s.ws_connect('http://127.0.0.1:9000/ws') as ws:
            # steer right first, then throttle 1 s (send every 100 ms, deadman is 0.6 s)
            for _ in range(3):
                await ws.send_str(json.dumps({'t': 0, 's': 127, 'b': False})); await asyncio.sleep(0.1)
            t0 = time.time()
            while time.time() - t0 < 1.0:
                await ws.send_str(json.dumps({'t': 70, 's': 127, 'b': False})); await asyncio.sleep(0.1)
            for _ in range(5):
                await ws.send_str(json.dumps({'t': 0, 's': 0, 'b': False})); await asyncio.sleep(0.1)
            print(f'done: throttle ran {time.time()-t0-0.5:.2f}s, then stopped')
asyncio.run(main())
