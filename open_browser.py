"""Wait until the dev server accepts connections, then open it in the default browser."""
import socket
import sys
import time
import webbrowser

url = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000/"
for _ in range(60):  # up to ~30 seconds
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", 8000)) == 0:
            break
    time.sleep(0.5)
webbrowser.open(url)
