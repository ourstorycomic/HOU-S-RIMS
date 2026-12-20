"""Create missing tables and optional initial administrator; never drop existing data."""
import os
from app import app
from models import db,User
from werkzeug.security import generate_password_hash
with app.app_context():
    db.create_all()
    password=os.getenv('INITIAL_ADMIN_PASSWORD')
    if password and not User.query.filter_by(username='admin').first():
        if len(password)<12:raise RuntimeError('INITIAL_ADMIN_PASSWORD must contain at least 12 characters.')
        db.session.add(User(username='admin',full_name='Quản trị hệ thống',email=os.getenv('INITIAL_ADMIN_EMAIL','admin@example.invalid'),role='admin',password_hash=generate_password_hash(password)))
        db.session.commit()
    print('Schema ready. Existing records preserved.')
