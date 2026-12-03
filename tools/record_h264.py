"""Record N seconds of kart H.264 (Annex-B) from the video worker websocket.

Run ON THE PI:  /opt/mk-live/venv/bin/python /tmp/record_h264.py /tmp/kart.h264 12
"""
import asyncio, time, aiohttp, sys
async def main():
    out=open(sys.argv[1],'wb'); n=k=0; t0=time.time()
    async with aiohttp.ClientSession() as s:
        async with s.ws_connect('http://127.0.0.1:9001/video.ws') as ws:
            async for m in ws:
                if m.type!=aiohttp.WSMsgType.BINARY: continue
                d=m.data
                if n==0 and d[0]!=1: continue   # start at keyframe
                out.write(d[1:]); n+=1; k+=d[0]==1
                if time.time()-t0>float(sys.argv[2]): break
    print("frames",n,"keyframes",k)
asyncio.run(main())
