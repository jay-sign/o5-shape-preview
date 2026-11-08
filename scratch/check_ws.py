with open(r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\server.py', 'r', encoding='utf-8') as f:
    text = f.read()

import re
ws_events = re.findall(r'"type":\s*"(\w+)"', text)
print('WebSocket event types in server.py:', set(ws_events))
