"""Starts CabinGuard and opens the dashboard in the browser.

Run:  python run.py              (then choose a scenario on the page)
      python run.py --no-browser (start the server only)
      python run.py --port 8001  (when port 8000 is taken)

Before starting, it checks the scikit-learn / lightgbm versions and that the port is free, and stops
with a clear message if not (README.md, 'How to run the dashboard').
"""
import argparse
import os
import sys
import threading
import time
import urllib.request
import webbrowser

HOST, PORT = "127.0.0.1", 8000


def open_browser_when_ready(url):
    for _ in range(1200):                 # the server answers once the data and the models are loaded
        try:
            urllib.request.urlopen(url, timeout=1)
            webbrowser.open(url)
            return
        except OSError:
            time.sleep(0.5)


if __name__ == "__main__":                # needed on Windows: the helper processes re-import this file
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--port", type=int, default=PORT)
    args = ap.parse_args()
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    from server.preflight import HOWTO, port_in_use, version_message, version_problems
    problems = version_problems()
    if problems:
        sys.exit("CabinGuard cannot start: the models need the pinned library versions.\n" + version_message(problems))
    if port_in_use(HOST, args.port):
        sys.exit(f"CabinGuard cannot start: port {args.port} is already in use (another dashboard still running?).\n"
                 f"Fix: stop the other server (Ctrl+C in its terminal), or start on another port:\n"
                 f"       python run.py --port {args.port + 1}\n"
                 f"     ({HOWTO}, 'Troubleshooting').")
    url = f"http://{HOST}:{args.port}/"
    print(f"CabinGuard dashboard: {url}  (Ctrl+C to stop)")
    if not args.no_browser:
        threading.Thread(target=open_browser_when_ready, args=(url,), daemon=True).start()
    import uvicorn
    uvicorn.run("server.app:app", host=HOST, port=args.port, log_level="warning")
