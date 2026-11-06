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
    line = json.dumps(obj) + "\n"
    proc.stdin.write(line)
    proc.stdin.flush()

def read_msg(timeout=5):
    start = time.time()
    while time.time() - start < timeout:
        line = proc.stdout.readline()
        if line:
            return json.loads(line)
        time.sleep(0.05)
    return None

# 1. Expect ready
msg1 = read_msg()
print("Backend event 1:", msg1)
assert msg1.get("event") == "ready", "Expected ready event"

# 2. set_data_dir
send_msg({"id": 1, "method": "set_data_dir", "params": {"path": str(app_dir)}})
resp2_ack = read_msg()
print("set_data_dir ack received:", resp2_ack)
assert resp2_ack.get("result") == "ok"

resp2_list = read_msg()
projects = resp2_list.get("result", [])
print(f"Projects list received: {len(projects)} projects listed")
assert len(projects) == 21, f"Expected 21 projects, got {len(projects)}"

# Check all projects have complete status and has_blend=True
for p in projects:
    name = p["name"]
    status = p["status"]
    has_blend = p["has_blend"]
    chat_count = p["chat_count"]
    print(f"  - {name[:35]}: status={status}, has_blend={has_blend}, chats={chat_count}")
    assert status == "complete", f"Project {name} has status {status}"
    assert has_blend is True, f"Project {name} has_blend is False"
    assert chat_count == 1, f"Project {name} chat_count is {chat_count}"

# 3. get_project on first project
slug0 = projects[0]["slug"]
send_msg({"id": 2, "method": "get_project", "params": {"slug": slug0}})
resp3 = read_msg()
assert resp3.get("result", {}).get("type") == "project", "Expected project result"
print(f"\nget_project({slug0}) verified: {resp3['result']['data']['name']}")

# 4. open_project test on an arbitrary directory
test_dir = app_dir / "projects" / slug0
send_msg({"id": 3, "method": "open_project", "params": {"path": str(test_dir)}})
resp4 = read_msg()
assert "project" in resp4.get("result", {}), "Expected project in open_project result"
print("open_project verified successfully!")

proc.terminate()
print("\n=============================================")
print("FULL BACKEND RPC LIFECYCLE VERIFICATION PASSED!")
print("=============================================")
