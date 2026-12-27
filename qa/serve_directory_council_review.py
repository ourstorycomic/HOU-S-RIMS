"""Synthetic browser fixture for directory management and council allocation."""
from serve_reported_review import *
with app.app_context():
    from datetime import time
    owner=db.session.get(User,1);owner.class_name='2410A08KS';owner.major='Cử nhân Công nghệ thông tin'
    topic=db.session.get(Topic,2);topic.status='approved';topic.field='Công nghệ phần mềm'
    seed_published_report(2)
    council=db.session.get(Council,1);council.meeting_time=time(9,0)
    db.session.commit()
if __name__=='__main__':app.run(host='127.0.0.1',port=5056,debug=False,use_reloader=False)
