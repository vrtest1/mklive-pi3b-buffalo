"""Ask a local vision model (Ollama) what the kart camera sees.

Usage (on the Mac):  python3 tools/vision_test.py [model]
Needs Ollama running locally; default model gemma3:27b.
"""
import base64, json, sys, time, urllib.request

PI = 'http://raspberrypi.local:9000'
MODEL = sys.argv[1] if len(sys.argv) > 1 else 'gemma3:27b'
PROMPT = ('You are driving a small RC kart; this is its front camera. Reply ONLY with JSON: '
          '{"scene": "<short Japanese description>", "obstacle_ahead": true/false, '
          '"action": "forward|left|right|stop|reverse"}')

jpg = urllib.request.urlopen(f'{PI}/worker/latest.jpg', timeout=5).read()
t = time.time()
req = urllib.request.Request('http://127.0.0.1:11434/api/generate', data=json.dumps({
    'model': MODEL, 'prompt': PROMPT, 'images': [base64.b64encode(jpg).decode()],
    'stream': False, 'format': 'json', 'options': {'temperature': 0}}).encode(),
    headers={'Content-Type': 'application/json'})
r = json.load(urllib.request.urlopen(req, timeout=300))
print(f'{time.time() - t:.1f}s ->', r['response'].strip())
