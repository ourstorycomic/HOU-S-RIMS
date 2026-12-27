"""Deliver durable application email from a persistent worker, separate from page requests."""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import app
from models import db
from email_utils import deliver_pending_mail


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--once',action='store_true')
    parser.add_argument('--interval',type=int,default=60)
    parser.add_argument('--limit',type=int,default=10)
    args=parser.parse_args()
    if not 10<=args.interval<=3600 or not 1<=args.limit<=50:
        parser.error('interval must be 10–3600 seconds and limit must be 1–50')
    while True:
        with app.app_context():
            try:print(json.dumps(deliver_pending_mail(args.limit,automatic_only=True)),flush=True)
            except Exception as error:
                db.session.rollback()
                print(json.dumps({'status':'worker_error','error_type':type(error).__name__}),flush=True)
            finally:db.session.remove()
        if args.once:break
        time.sleep(args.interval)


if __name__=='__main__':main()
