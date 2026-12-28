"""Synthetic roles for degree filters, selectable suggestions and research alignment."""
from serve_reported_review import *
with app.app_context():
    for user in User.query.filter(User.id.between(100,125)).all():user.major='Cử nhân Công nghệ phần mềm'
    db.session.commit()
if __name__=='__main__':app.run(host='127.0.0.1',port=5056,debug=False,use_reloader=False)
