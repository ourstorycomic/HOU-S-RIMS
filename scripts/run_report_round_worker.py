"""Publish scheduled report notices and queue reminder email; never sends SMTP."""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import app
from models import db
from submission_rounds import dispatch_round_reminders


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--once', action='store_true')
    parser.add_argument('--interval', type=int, default=60)
    args = parser.parse_args()
    if not 10 <= args.interval <= 3600:
        parser.error('interval must be between 10 and 3600 seconds')
    print(json.dumps({'worker': 'report-rounds', 'interval': args.interval, 'smtp_delivery': False}), flush=True)
    while True:
        with app.app_context():
            try:
                queued = dispatch_round_reminders()
                if queued or args.once:
                    print(json.dumps({'notices_queued': queued}), flush=True)
            except Exception as error:
                db.session.rollback()
                print(json.dumps({'worker_error': type(error).__name__, 'retry_next_cycle': True}), flush=True)
            finally:
                db.session.remove()
        if args.once:
            break
        time.sleep(args.interval)


if __name__ == '__main__':
    main()
