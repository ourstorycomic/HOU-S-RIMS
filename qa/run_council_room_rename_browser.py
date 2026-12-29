"""Run the calendar browser checks with owned, disposable local processes."""
import os
from pathlib import Path
import subprocess
import socket
import sys
import time
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
QA = ROOT / 'qa'


def ready(url, process):
    for _ in range(100):
        if process.poll() is not None:
            raise RuntimeError(f'QA process exited with {process.returncode}')
        try:
            with urlopen(url, timeout=1):
                return
        except OSError:
            time.sleep(.2)
    raise RuntimeError('QA service did not start: ' + url)


if __name__ == '__main__':
    processes = []
    try:
        # Never attach to or close a browser/server belonging to another task.
        for port in (5067, 9237):
            with socket.socket() as connection:
                connection.settimeout(1)
                if connection.connect_ex(('127.0.0.1', port)) == 0:
                    raise RuntimeError(f'Cổng QA {port} đang được dùng; không khởi động kiểm tra.')
        with (QA / 'council-room-rename-browser-server.log').open('w', encoding='utf-8') as server_log, (QA / 'council-room-rename-chrome.log').open('w', encoding='utf-8') as chrome_log:
            server = subprocess.Popen([sys.executable, '-X', 'utf8', str(QA / 'serve_council_room_rename_review.py')], cwd=ROOT, stdout=server_log, stderr=subprocess.STDOUT)
            processes.append(server); ready('http://127.0.0.1:5067/login', server)
            chrome = subprocess.Popen([r'C:\Program Files\Google\Chrome\Application\chrome.exe', '--headless=new',
                '--no-sandbox', '--disable-gpu', '--remote-debugging-port=9237',
                '--user-data-dir=' + str(QA / 'chrome-council-room-rename'), '--no-first-run', 'about:blank'],
                stdout=chrome_log, stderr=subprocess.STDOUT)
            processes.append(chrome); ready('http://127.0.0.1:9237/json/version', chrome)
            result = subprocess.run(['node', '--experimental-websocket', str(QA / 'check_council_room_rename_browser.mjs')], cwd=ROOT)
            raise SystemExit(result.returncode)
    finally:
        for process in reversed(processes):
            if process.poll() is None:
                process.terminate()
                try: process.wait(timeout=10)
                except subprocess.TimeoutExpired: process.kill()
