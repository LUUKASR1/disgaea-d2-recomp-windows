"""Verifies RecompAchievements bridge messages over Unix socket and Android TCP channels."""
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading


def run_case(exe, tcp):
    if tcp:
        key = os.urandom(16).hex()
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        session = f"tcp:{srv.getsockname()[1]}:{key}"
    else:
        session = os.path.join(tempfile.mkdtemp(), "rl.sock")
        srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        srv.bind(session)
        srv.listen(1)

    got = []
    key_ok = not tcp

    def serve():
        nonlocal key_ok
        conn, _ = srv.accept()
        with conn:
            f = conn.makefile("rwb")
            if tcp:
                key_ok = f.readline().rstrip(b"\r\n").decode() == key
                if not key_ok:
                    return
            for raw in f:
                m = json.loads(raw)
                got.append(m)
                if m["t"] == "hello":
                    f.write(b'{"t":"quiet"}\n')
                    f.flush()

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    try:
        out = subprocess.run(
            [exe],
            env=dict(os.environ, RL_SESSION=session),
            capture_output=True,
            text=True,
            timeout=15,
            check=True,
        )
    finally:
        thread.join(timeout=2)
        srv.close()

    types = [m["t"] for m in got]
    hello = next((m for m in got if m["t"] == "hello"), {})
    natives = [m for m in got if m["t"] == "native"]
    ok = (
        key_ok
        and types[0] == "hello"
        and hello.get("console") == "ps3"
        and hello.get("game") == "disgaea-d2-recomp-windows"
        and "quiet=1" in out.stdout
        and not any(m.get("id", -1) <= 0 for m in natives)
        and any(m.get("id") == 1 and m.get("earlier") is True for m in natives)
        and any(m.get("id") == 2 and "earlier" not in m for m in natives)
        and any(m["t"] == "save_loaded" for m in got)
        and any(m["t"] == "casual" and m.get("reason") == "cheats" for m in got)
    )
    if not ok:
        print(f"FAIL (tcp={tcp}): stdout={out.stdout!r} got={json.dumps(got)}")
        return False
    print(f"PASS (tcp={tcp}): {len(got)} messages verified")
    return True


def main():
    exe = sys.argv[1]
    # Also verify standalone execution (no RL_SESSION) succeeds cleanly with quiet=0.
    standalone = subprocess.run(
        [exe],
        env={k: v for k, v in os.environ.items() if k not in ("RL_SESSION", "RL_ACH_TEST")},
        capture_output=True,
        text=True,
        timeout=10,
        check=True,
    )
    if "quiet=0" not in standalone.stdout:
        print("FAIL (standalone):", standalone.stdout)
        sys.exit(1)
    print("PASS (standalone): quiet=0")
    if not (run_case(exe, False) and run_case(exe, True)):
        sys.exit(1)


if __name__ == "__main__":
    main()
