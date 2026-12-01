import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import venv
import webbrowser
from pathlib import Path

ROOT = Path(__file__).parent
os.chdir(ROOT)
PREF = 8138


def launch():
    location = ROOT / ".venv"
    python = location / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not python.exists():
        venv.EnvBuilder(with_pip=True).create(location)
    check = subprocess.run([str(python), "-c", "import fastapi, uvicorn, sqlalchemy, jinja2, jwt, python_multipart"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if check.returncode:
        subprocess.check_call([str(python), "-m", "pip", "install", "-r", "requirements.txt"])
    with socket.socket() as sock:
        for port in range(PREF, PREF + 40):
            try:
                sock.bind(("127.0.0.1", port))
                break
            except OSError:
                continue
        else:
            raise RuntimeError("No available port in the range 8138–8177.")
    address = f"http://127.0.0.1:{port}/"
    print("DariQai:", address, flush=True)
    process = subprocess.Popen([str(python), "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(port)])

    def open_page():
        for _ in range(80):
            if process.poll() is not None:
                return
            try:
                with urllib.request.urlopen(address, timeout=1):
                    webbrowser.open(address)
                    return
            except OSError:
                time.sleep(.25)

    threading.Thread(target=open_page, daemon=True).start()
    try:
        return process.wait()
    except KeyboardInterrupt:
        process.terminate()
        return process.wait()


if __name__ == "__main__":
    raise SystemExit(launch())
