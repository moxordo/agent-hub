import json, os, subprocess, time, urllib.request
os.chdir(os.path.dirname(__file__))
for suffix in ["", "-wal", "-shm"]:
    try: os.remove("/tmp/agent-bridge-test.sqlite3" + suffix)
    except FileNotFoundError: pass
env = {**os.environ, "AGENT_BRIDGE_DB": "/tmp/agent-bridge-test.sqlite3"}
broker = subprocess.Popen(["python3", "broker.py", "--port", "8765"], env=env,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
try:
    time.sleep(0.5)
    print(urllib.request.urlopen("http://127.0.0.1:8765/health").read().decode())
    msgs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25"}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "submit_task", "arguments": {"title": "hello", "requester": "muse", "assignee": "claude-code", "idempotency_key": "smoke-1"}}},
        {"jsonrpc": "2.0", "id": 3, "method": "events/poll", "params": {"after": 0}},
    ]
    out = subprocess.check_output(["python3", "mcp_server.py"],
                                  input="\n".join(map(json.dumps, msgs)), text=True)
    for line in out.splitlines():
        obj = json.loads(line)
        print(obj["id"], "error" if "error" in obj else "ok")
finally:
    broker.terminate()
