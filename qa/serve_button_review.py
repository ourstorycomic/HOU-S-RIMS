"""Disposable button-layout fixtures; inherits synthetic users and blocked mail."""
from serve_reported_review import app

# Let visual checks see template edits without reusing a compiled page.
app.jinja_env.auto_reload = True

if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5056, debug=False, use_reloader=False)
