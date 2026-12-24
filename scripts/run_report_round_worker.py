"""Publish report notices; optionally deliver only the report-round mail queue."""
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
    parser.add_argument('--send-mail', action='store_true', help='Deliver report-round email only; leaves other queues unchanged')
    args = parser.parse_args()
    if not 10 <= args.interval <= 3600:
        parser.error('interval must be between 10 and 3600 seconds')
    print(json.dumps({'worker': 'report-rounds', 'interval': args.interval, 'smtp_delivery': args.send_mail}), flush=True)
    while True:
        with app.app_context():
            try:
                queued = dispatch_round_reminders()
                delivered = 0
                if args.send_mail:
                    from email_utils import drain_outbox
                    from report_notices import smtp_configured, MAIL_CATEGORY
                    if smtp_configured():
                        delivered = drain_outbox(category=MAIL_CATEGORY)
                    else:
                        print(json.dumps({'mail_status':'configuration_missing','queued_mail_preserved':True}), flush=True)
                if queued or delivered or args.once:
                    print(json.dumps({'notices_queued': queued, 'emails_delivered':delivered}), flush=True)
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
