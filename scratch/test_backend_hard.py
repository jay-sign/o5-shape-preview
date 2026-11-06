import json
import subprocess
import time
import sys
import threading
from pathlib import Path

app_dir = Path(r"C:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview")
python_exe = app_dir / ".venv" / "Scripts" / "python.exe"
server_py = app_dir / "server.py"

print(f"Testing backend server with robust RPC queue: {server_py}")

proc = subprocess.Popen(
    [str(python_exe), str(server_py)],
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    text=True,
    cwd=str(app_dir),
    bufsize=1
)

responses = {}
events = []
response_events = {} # id -> threading.Event
ready_event_signal = threading.Event()

def stdout_reader():
    for line in iter(proc.stdout.readline, ''):
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
            req_id = msg.get("id")
            if req_id is not None and req_id > 0:
                responses[req_id] = msg
                if req_id in response_events:
                    response_events[req_id].set()
            else:
                events.append(msg)
                if msg.get("event") == "ready":
                    ready_event_signal.set()
        except Exception as e:
            pass

reader_thread = threading.Thread(target=stdout_reader, daemon=True)
reader_thread.start()

def send_rpc(method, params={}, req_id=None, timeout=6):
    global req_counter
    if req_id is None:
        req_counter += 1
        req_id = req_counter
    ev = threading.Event()
    response_events[req_id] = ev
    payload = json.dumps({"id": req_id, "method": method, "params": params}) + "\n"
    proc.stdin.write(payload)
    proc.stdin.flush()
    if ev.wait(timeout=timeout):
        return responses.get(req_id)
    return None

req_counter = 100
results = []

def record(test_name, passed, detail=""):
    results.append((test_name, passed, detail))
    status = "PASS" if passed else "FAIL"
    print(f"[{status}] {test_name}: {detail}")

try:
    # 1. Startup ready event (wait up to 5s)
    is_ready = ready_event_signal.wait(timeout=10)
    record("1. Startup ready event", is_ready, "Server emitted event: ready")

    # 2. Ping method
    m_ping = send_rpc("ping")
    record("2. Ping method", m_ping is not None and m_ping.get("result") == "pong", str(m_ping))

    # 3. set_data_dir
    m_set_data = send_rpc("set_data_dir", {"path": str(app_dir)})
    record("3. set_data_dir ack", m_set_data is not None and m_set_data.get("result") == "ok", str(m_set_data))

    # 4. list_projects direct RPC call
    m_list = send_rpc("list_projects")
    p_direct = m_list.get("result", []) if m_list else []
    record("4. list_projects RPC call", isinstance(p_direct, list) and len(p_direct) > 0, f"Got {len(p_direct)} projects")

    # 5. get_project
    test_slug = p_direct[0]["slug"] if p_direct else None
    if test_slug:
        m_get = send_rpc("get_project", {"slug": test_slug})
        record("5. get_project RPC call", m_get is not None and m_get.get("result", {}).get("type") == "project", f"Slug: {test_slug}")

    # 6. create_project (temporary)
    temp_name = "Hard Audit Temp Project"
    m_create = send_rpc("create_project", {"name": temp_name})
    created_proj = m_create.get("result", {}).get("project") if m_create else None
    created_slug = m_create.get("result", {}).get("slug") if m_create else (created_proj.get("slug") if created_proj else None)
    record("6. create_project RPC call", created_slug is not None, f"Created slug: {created_slug}")

    # 7. rename_project
    if created_slug:
        m_rename = send_rpc("rename_project", {"slug": created_slug, "prompt": "Renamed Hard Audit Project"})
        record("7. rename_project RPC call", m_rename is not None and "error" not in m_rename, str(m_rename))

    # 8. new_chat under created project
    if created_slug:
        m_chat = send_rpc("new_chat", {"project": created_slug, "prompt": "Hard audit prompt for simulation"})
        chat_id = m_chat.get("result", {}).get("chat_id") if m_chat else None
        record("8. new_chat RPC call", chat_id is not None, f"chat_id={chat_id}")

        # 9. list_chats
        m_chats = send_rpc("list_chats", {"project": created_slug})
        chat_list = m_chats.get("result", {}).get("data", []) if m_chats else []
        record("9. list_chats RPC call", isinstance(chat_list, list) and len(chat_list) >= 1, f"Found {len(chat_list)} chats")

        # 10. get_chat
        if chat_id:
            m_get_chat = send_rpc("get_chat", {"project": created_slug, "chat_id": chat_id})
            chat_data = m_get_chat.get("result", {}).get("data") if m_get_chat else None
            record("10. get_chat RPC call", chat_data is not None and chat_data.get("chat_id") == chat_id, f"Prompt: {chat_data.get('prompt') if chat_data else None}")

            # 11. delete_chat
            m_del_chat = send_rpc("delete_chat", {"project": created_slug, "chat_id": chat_id})
            record("11. delete_chat RPC call", m_del_chat is not None and "error" not in m_del_chat, str(m_del_chat))

    # 12. delete_project
    if created_slug:
        m_del_proj = send_rpc("delete_project", {"slug": created_slug})
        record("12. delete_project RPC call", m_del_proj is not None and "error" not in m_del_proj, str(m_del_proj))

    # 13. cancel with no build running
    m_cancel = send_rpc("cancel")
    record("13. cancel when idle", m_cancel is not None and ("error" not in m_cancel or m_cancel.get("result") in ["ok", "idle"]), str(m_cancel))

    # 14. send_guidance with no build running
    m_guide = send_rpc("send_guidance", {"message": "Test steering"})
    record("14. send_guidance error handling", m_guide is not None and "error" in m_guide, f"Got expected error: {m_guide.get('error') if m_guide else None}")

    # 15. explorer_status
    m_exp = send_rpc("explorer_status")
    record("15. explorer_status RPC call", m_exp is not None and ("result" in m_exp or "status" in m_exp), str(m_exp))

    # 16. list_models
    m_models = send_rpc("list_models")
    models_dict = m_models.get("result", {}) if m_models else {}
    cloud_models = models_dict.get("cloud", [])
    record("16. list_models RPC call", isinstance(cloud_models, list) and len(cloud_models) > 0, f"Found {len(cloud_models)} cloud models")

    # 17. unknown method error handling
    m_unknown = send_rpc("non_existent_method_xyz")
    record("17. unknown method error handling", m_unknown is not None and "error" in m_unknown, str(m_unknown.get("error") if m_unknown else None))

    # 18. active_slug property safety
    m_active = send_rpc("list_projects")
    record("18. active_slug property safety", m_active is not None and isinstance(m_active.get("result"), list), f"{len(m_active.get('result', []))} projects returned without active_slug exception")

except Exception as ex:
    print(f"Exception during testing: {ex}")
    import traceback
    traceback.print_exc()

finally:
    proc.terminate()
    try:
        proc.wait(timeout=2)
    except:
        proc.kill()

print("\n" + "="*50)
print(f"BACKEND HARD AUDIT COMPLETED: {sum(1 for r in results if r[1])}/{len(results)} PASSED")
print("="*50)
