"""Private Vercel worker: immediate handoff with a scheduled recovery sweep."""
from datetime import timedelta,datetime
from vercel.schedules import schedule


@schedule(cron='*/15 * * * *',name='deliver',timezone='Asia/Ho_Chi_Minh',
          max_duration=timedelta(seconds=240),regions=['hnd1'])
def deliver():
    import os
    if os.getenv('VERCEL_ENV')!='production':
        return {'status':'disabled_outside_production','delivered':0}
    from app import app
    from models import db,OutgoingEmail
    from email_utils import deliver_pending_mail,automatic_outbox,request_mail_delivery
    with app.app_context():
        try:
            result=deliver_pending_mail(limit=10,automatic_only=True)
            ready=automatic_outbox().filter(OutgoingEmail.status=='pending',
                OutgoingEmail.available_at<=datetime.utcnow()).first()
            if result['status']=='ready' and ready:
                request_mail_delivery()
            return result
        except Exception:
            db.session.rollback()
            raise
        finally:
            db.session.remove()
