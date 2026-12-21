"""Browser checks against disposable fixtures on 5055, with SMTP blocked."""
from audit_runtime import app, db, seed
from flask import session, redirect, abort
from secrets import token_urlsafe

# Cookies are scoped by host, not port: a QA login must never replace the
# application's session on 127.0.0.1:5000 in the same browser profile.
app.config.update(SESSION_COOKIE_NAME='hou_qa_report_rounds', SECRET_KEY=token_urlsafe(48))

@app.route('/qa/fixture/<role>')
def fixture(role):
    from models import User
    ids = {'faculty': 20, 'admin': 21, 'student': 1, 'lecturer': 10}
    if role not in ids:
        abort(404)
    user = db.session.get(User, ids[role])
    session.clear()
    session.update(user_id=user.id, role=user.role, user_name=user.full_name, academic_year='2026-2027')
    return redirect('/faculty/report-rounds' if role in ('faculty', 'admin') else '/student/submit' if role == 'student' else '/lecturer/progress')

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        seed()
    app.run(host='127.0.0.1', port=5055, debug=False, use_reloader=False)
