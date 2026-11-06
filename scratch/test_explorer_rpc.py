import json
import subprocess
import time
from pathlib import Path

python_exe = Path(r"C:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\.venv\Scripts\python.exe")
server_py = Path(r"C:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\server.py")
app_dir = Path(r"C:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview")

proc = subprocess.Popen(
    [str(python_exe), str(server_py)],
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    text=True,
    cwd=str(app_dir),
    bufsize=1
)

def send_msg(obj):
    proc.stdin.write(json.dumps(obj) + "\n")
    proc.stdin.flush()

def read_msg(timeout=10):
    start = time.time()
    while time.time() - start < timeout:
        line = proc.stdout.readline()
        if line:
            return json.loads(line)
        time.sleep(0.05)
    return None

# Wait for ready
ready = read_msg()
print("Ready:", ready)

# Set data dir
send_msg({"id": 1, "method": "set_data_dir", "params": {"path": str(app_dir)}})
ack = read_msg()
projects_msg = read_msg()
slug = "cartoon_style_european_village_blue__7af67f"

print(f"Testing start_explorer on {slug}...")
send_msg({"id": 10, "method": "start_explorer", "params": {"slug": slug}})
resp = read_msg(timeout=15)
print("start_explorer response:", resp)

if resp and resp.get("result", {}).get("ok"):
    print("start_explorer SUCCESS: Live 3D explorer started on", resp["result"].get("url"))

# Stop explorer
send_msg({"id": 11, "method": "stop_explorer", "params": {}})
resp_stop = read_msg(timeout=5)
print("stop_explorer response:", resp_stop)

proc.terminate()
