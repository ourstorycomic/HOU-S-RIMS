"""Run email download checks with owned QA services and fresh browser contexts."""
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.request import urlopen

ROOT=Path(__file__).resolve().parents[1]
QA=ROOT/'qa'


def ready(url,process):
    for _ in range(100):
        if process.poll() is not None:
            raise RuntimeError(f'QA process exited with {process.returncode}')
        try:
            with urlopen(url,timeout=1):return
        except OSError:time.sleep(.2)
    raise RuntimeError('QA service did not start: '+url)


if __name__=='__main__':
    processes=[]
    try:
        for port in (5056,9227):
            with socket.socket() as connection:
                connection.settimeout(1)
                if connection.connect_ex(('127.0.0.1',port))==0:
                    raise RuntimeError(f'Cổng QA {port} đang được dùng; không khởi động kiểm tra.')
        hidden=getattr(subprocess,'CREATE_NO_WINDOW',0)
        with (QA/'email-download-browser-server.log').open('w',encoding='utf-8') as server_log, (QA/'email-download-chrome.log').open('w',encoding='utf-8') as chrome_log:
            server=subprocess.Popen([sys.executable,'-X','utf8',str(QA/'serve_email_download_review.py')],
                cwd=ROOT,stdout=server_log,stderr=subprocess.STDOUT,creationflags=hidden)
            processes.append(server);ready('http://127.0.0.1:5056/login',server)
            chrome=subprocess.Popen([r'C:\Program Files\Google\Chrome\Application\chrome.exe','--headless=new',
                '--no-sandbox','--disable-gpu','--remote-debugging-port=9227',
                '--user-data-dir='+str(QA/'chrome-email-download'),'--no-first-run','about:blank'],
                stdout=chrome_log,stderr=subprocess.STDOUT,creationflags=hidden)
            processes.append(chrome);ready('http://127.0.0.1:9227/json/version',chrome)
            environment=os.environ.copy()
            environment.update(HOU_QA_EMAIL_DOWNLOAD='1',HOU_QA_BROWSER_FILTER='email download|no runtime')
            result=subprocess.run(['node','--experimental-websocket',str(QA/'check_creation_workspace_browser.mjs')],
                cwd=ROOT,env=environment)
            raise SystemExit(result.returncode)
    finally:
        for process in reversed(processes):
            if process.poll() is None:
                process.terminate()
                try:process.wait(timeout=10)
                except subprocess.TimeoutExpired:process.kill()
