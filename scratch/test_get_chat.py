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

def read_msg(timeout=5):
    start = time.time()
    while time.time() - start < timeout:
        line = proc.stdout.readline()
        if line:
            return json.loads(line)
        time.sleep(0.05)
    return None

# Ready
read_msg()

# set_data_dir
send_msg({"id": 1, "method": "set_data_dir", "params": {"path": str(app_dir)}})
read_msg() # ack
projects_msg = read_msg()
projects = projects_msg.get("result", [])
sample = projects[0]
slug = sample["slug"]
chat_id = sample["chats"][0]["chat_id"]

print(f"Testing get_chat for project: {slug}, chat_id: {chat_id}")
send_msg({"id": 2, "method": "get_chat", "params": {"project": slug, "chat_id": chat_id}})
chat_resp = read_msg()
print("get_chat response type:", chat_resp.get("result", {}).get("type"))
data = chat_resp.get("result", {}).get("data", {})
print("data fields:", list(data.keys()))
print("has_blend:", data.get("has_blend"))
print("blend_path:", data.get("blend_path"))
print("log length:", len(data.get("log", [])))
print("artifacts count:", len(data.get("artifacts_list", [])))
print("contract preview:", data.get("contract", "")[:80])

assert data.get("has_blend") is True, "has_blend should be True"
assert data.get("blend_path"), "blend_path should not be None"

proc.terminate()
print("get_chat verification PASSED!")
