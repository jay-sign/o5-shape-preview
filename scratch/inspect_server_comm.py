with open(r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\server.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

import re
print("Searching server.py for communication keywords:")
for i, l in enumerate(lines):
    if any(k in l for k in ['websocket', 'WebSocket', 'sse', 'EventSource', 'broadcast', 'emit', 'postMessage']):
        print(f'{i+1}: {l.strip()[:100]}')
