"""Run every five minutes from Windows Task Scheduler or deployment cron."""
import sys,json,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import app
from event_mailer import check_and_send_deadline_reminders
from email_utils import drain_outbox

def main():
    with app.app_context():
        from submission_rounds import dispatch_round_reminders
        round_notices = dispatch_round_reminders()
        reminders=check_and_send_deadline_reminders()
        delivered=drain_outbox()
        from models import db,RevokedToken
        from datetime import datetime
        RevokedToken.query.filter(RevokedToken.expires_at<datetime.utcnow()).delete(synchronize_session=False)
        db.session.commit()
        root=Path(app.config['UPLOAD_FOLDER']).resolve()
        removed=0
        for metadata in root.glob('*.meta.json'):
            try:
                info=json.loads(metadata.read_text(encoding='utf-8'))
                if time.time()-float(info.get('created_at',time.time()))<30*86400:continue
                name=metadata.name.removesuffix('.meta.json')
                if Path(name).name!=name:continue
                for candidate in (root/name,root/(name+'.snapshot.json'),metadata):
                    if candidate.is_file():candidate.unlink()
                removed+=1
            except (ValueError,OSError):app.logger.exception('Dataset cleanup failed')
        print(f'Report-round notices queued: {round_notices}; other reminders: {len(reminders)}; emails delivered: {delivered}; expired datasets removed: {removed}')
if __name__=='__main__':main()
