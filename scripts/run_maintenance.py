"""Run every five minutes from Windows Task Scheduler or deployment cron."""
import sys,json,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import app
from event_mailer import check_and_send_deadline_reminders
from email_utils import deliver_pending_mail

def main():
    with app.app_context():
        from submission_rounds import dispatch_round_reminders
        round_notices = dispatch_round_reminders()
        reminders=check_and_send_deadline_reminders()
        mail=deliver_pending_mail(limit=50,automatic_only=True)
        delivered=mail['delivered']
        from models import db,RevokedToken
        from datetime import datetime
        RevokedToken.query.filter(RevokedToken.expires_at<datetime.utcnow()).delete(synchronize_session=False)
        db.session.commit()
        from datasets import cleanup_datasets
        removed=cleanup_datasets()
        print(f'Report-round notices queued: {round_notices}; reminders queued: {len(reminders)}; emails delivered: {delivered}; expired datasets removed: {removed}')
        print(f'Mail worker status: {mail["status"]}')
if __name__=='__main__':main()
