# app.py
import numpy as np
np.long = np.int64
np.ulong = np.uint64
np.longlong = np.int64
np.ulonglong = np.uint64
np.float = np.float64
np.bool = np.bool_
from flask import Flask, render_template, send_from_directory
from routes import init_routes
from dotenv import load_dotenv
import os
from models import db
from flask_jwt_extended import JWTManager
from flasgger import Swagger

load_dotenv(override=False)

from academic_year import current_academic_year

is_serverless = bool(os.getenv('VERCEL') or os.getenv('AWS_LAMBDA_FUNCTION_NAME') or os.getenv('LAMBDA_TASK_ROOT'))

app = Flask(__name__)
from functools import lru_cache
@lru_cache(maxsize=128)
def asset_version(filename):
    import hashlib
    from pathlib import Path
    root=Path(app.static_folder).resolve();path=(root/filename).resolve()
    if not path.is_relative_to(root):raise ValueError('Invalid static asset')
    try:return hashlib.sha256(path.read_bytes()).hexdigest()[:16]
    except OSError:return os.getenv('VERCEL_GIT_COMMIT_SHA','20261229.4')
app.jinja_env.globals['asset_version']=asset_version
app.jinja_env.globals['current_academic_year'] = current_academic_year
import json
def decode_json(value):
    try:
        return json.loads(value) if isinstance(value,str) else value
    except (ValueError,TypeError):
        return []
app.jinja_env.filters['from_json'] = decode_json
from communications import notification_record
app.jinja_env.filters['notification_record'] = notification_record
from profile_evidence import status_for,official_records,private_access
from business_rules import lecturer_research_interests
app.jinja_env.globals.update(profile_verification=status_for,official_profile_records=official_records,
                             profile_evidence_access=private_access,lecturer_research_interests=lecturer_research_interests)
import secrets
from pathlib import Path
def configured_secret(name):
    value = os.getenv(name)
    if value:
        if len(value) < 32:
            raise RuntimeError(f'{name} must contain at least 32 characters.')
        return value
    if is_serverless or os.getenv('APP_ENV') == 'production':
        raise RuntimeError(f'{name} is required in production.')
    folder = Path(app.instance_path)
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / (name.lower() + '.key')
    try:
        with file.open('x', encoding='utf-8') as stream:
            stream.write(secrets.token_urlsafe(48))
    except FileExistsError:
        pass
    return file.read_text(encoding='utf-8').strip()
app.secret_key = configured_secret('SECRET_KEY')
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
                  SESSION_COOKIE_SECURE=os.getenv('APP_ENV') == 'production')

from upload_store import configure_uploads
configure_uploads(app, is_serverless)
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024 # 50MB

# Swagger setup
swagger = Swagger(app)

# Database configuration
db_url = (os.getenv('DATABASE_URL') or os.getenv('SUPABASE_DB_URL') or '').strip()
if is_serverless and (not db_url or '[YOUR-' in db_url or db_url.startswith('sqlite:')):
    raise RuntimeError('A persistent PostgreSQL DATABASE_URL is required in serverless deployments.')
if not db_url or '[YOUR-' in db_url:
    db_url = 'sqlite:///database.db'
elif db_url.startswith("postgres://"):
    db_url = db_url.replace("postgres://", "postgresql+psycopg2://", 1)
elif db_url.startswith("postgresql://") and not db_url.startswith("postgresql+"):
    db_url = db_url.replace("postgresql://", "postgresql+psycopg2://", 1)

app.config['SQLALCHEMY_DATABASE_URI'] = db_url
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
if not db_url.startswith('sqlite:'):
    app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {
        'pool_pre_ping': True,
        'pool_recycle': 300,
        # Shared transaction poolers can reuse a backend whose session defaults
        # were changed by another client. Every application transaction writes
        # explicitly, rather than inheriting an accidental read-only default.
        'execution_options': {'postgresql_readonly': False},
    }

# Cấu hình JWT
app.config['JWT_SECRET_KEY'] = configured_secret('JWT_SECRET_KEY')
jwt = JWTManager(app)
@jwt.token_in_blocklist_loader
def token_revoked(headers,payload):
    from models import RevokedToken
    return db.session.get(RevokedToken,payload['jti']) is not None

db.init_app(app)
from sqlalchemy import event
with app.app_context():
    if db_url.startswith('sqlite:'):
        @event.listens_for(db.engine, 'connect')
        def enable_foreign_keys(connection, record):
            connection.execute('PRAGMA foreign_keys=ON')

from security import install_security, browser_file_navigation
install_security(app)
from html_safety import install_sanitizer, rich_text
install_sanitizer()
from live_revision import install_live_revision
install_live_revision()
app.add_template_filter(rich_text, 'rich_text')
from email_utils import install_mail_outbox
install_mail_outbox(app)

from research_directions import RESEARCH_FIELDS,LEGACY_DIRECTIONS
app.jinja_env.globals.update(research_directions=tuple(RESEARCH_FIELDS),research_keywords=RESEARCH_FIELDS,research_aliases=LEGACY_DIRECTIONS)
from majors import canonical_major,major_label,major_options,IT_MAJORS
app.jinja_env.filters['major_name']=major_label
app.jinja_env.filters['major_value']=canonical_major
app.jinja_env.globals.update(major_options=major_options,it_majors=IT_MAJORS)

from werkzeug.exceptions import HTTPException
@app.errorhandler(HTTPException)
def http_error(error):
    from flask import request, jsonify
    if request.path.startswith('/api/'):
        db.session.rollback()
        if browser_file_navigation():
            return error
        payload = {'error': error.description}
        if getattr(error, 'api_code', None): payload['code'] = error.api_code
        return jsonify(payload), error.code
    return error

@app.errorhandler(ValueError)
def validation_error(error):
    from flask import jsonify
    db.session.rollback()
    return jsonify(error=str(error)),400

@app.errorhandler(500)
def internal_error(error):
    from flask import request, jsonify
    db.session.rollback()
    if request.path.startswith('/api/'):
        return jsonify(error='Không thể xử lý yêu cầu. Vui lòng thử lại hoặc liên hệ quản trị.'), 500
    return 'Không thể xử lý yêu cầu.', 500

@app.context_processor
def inject_global_user():
    from flask import session, g
    from models import User, Batch
    from business_rules import now_local
    user_id = session.get('user_id')
    current_user = getattr(g, 'user', None)
    active_batches = Batch.query.filter_by(status='active').all() if user_id else []
    active_batch = active_batches[0] if active_batches else None
    from research_community import can_access
    from live_revision import current_revision
    return dict(current_user=current_user, portal_revision=current_revision() if current_user else 0, community_chat_available=can_access(current_user), active_batches=active_batches, active_batch=active_batch,
                current_calendar_year=now_local().year)

init_routes(app)
from API.routes import init_api_routes
init_api_routes(app)

# The root URL is owned by web.home; avoid a second shadowed registration.

@app.route('/profile/<string:identifier>')
def view_profile(identifier):
    from flask import session, redirect, url_for, render_template
    from models import User, Skill, Achievement, Experience, Topic, Notification, Batch, Group, GroupMember
    from datetime import datetime
    
    user_id = session.get('user_id')
    role = session.get('role')
    if not user_id: return redirect(url_for('auth.login'))
    
    current_user = User.query.get(user_id)
    current_time = datetime.utcnow()
    current_year = session.get('academic_year', '2025-2026')
    active_batch = Batch.query.filter_by(academic_year=current_year, status='active').first()
    
    context = {
        'current_user': current_user,
        'current_time': current_time,
        'active_batch': active_batch,
        'notifications': Notification.query.filter_by(user_id=user_id).order_by(Notification.is_read.asc(), Notification.created_at.desc()).all(),
    }
    
    if role == 'student':
        context['notifications'] = Notification.query.filter_by(user_id=user_id).order_by(Notification.is_read.asc(), Notification.created_at.desc()).all()
        context['global_my_groups_count'] = Group.query.join(GroupMember).join(Batch).filter(GroupMember.student_id == user_id, Batch.status == 'active').count()
        context['all_students'] = User.query.filter(User.role.ilike('student')).all()
    elif role == 'lecturer':
        context['global_pending_topics_count'] = Topic.query.filter_by(mentor_id=user_id, status='pending').count()
        context['global_my_groups_count'] = Topic.query.filter(Topic.mentor_id == user_id, Topic.status == 'approved', Topic.group_id.isnot(None)).count()
    elif role in ('faculty', 'admin'):
        from routes.faculty_bp import inject_common_data
        context.update(inject_common_data())
    
    # Try to find by student_id first, then by username, then by ID as integer if numeric
    from sqlalchemy import or_
    conditions = [(User.student_id == identifier), (User.username == identifier)]
    if identifier.isdigit():
        conditions.append(User.id == int(identifier))
    user = db.session.get(User, int(identifier)) if identifier.isdigit() else None
    user = user or User.query.filter(or_(*conditions)).first_or_404()
    if str(identifier) != str(user.id):
        return redirect(url_for('view_profile', identifier=user.id))
    if (user.role or '').lower() == 'lecturer':
        from mentor_profile import portfolio_context
        context.update(portfolio_context(user))
    
    # Get portfolio data if student
    skills = Skill.query.filter_by(student_id=user.id).all()
    achievements = Achievement.query.filter_by(student_id=user.id).all()
    experiences = Experience.query.filter_by(student_id=user.id).all()
    
    return render_template('profile.html', profile_user=user, skills=skills, achievements=achievements, experiences=experiences, **context)

@app.route('/static/uploads/<path:filename>')
def serve_static_uploads_fallback(filename):
    from upload_store import stored_upload
    from flask import send_file
    durable = stored_upload('uploads/' + filename)
    if durable.is_file():
        return send_file(durable)
    # 0. Check in /tmp/uploads (for Vercel / serverless runtime)
    tmp_uploads = '/tmp/uploads'
    basename = os.path.basename(filename)
    # All namespaces, including decisions, transcripts and avatars, retain their exact path.
    runtime_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    if os.path.isfile(runtime_path):
        return send_from_directory(app.config['UPLOAD_FOLDER'], filename)
    if os.path.isdir(tmp_uploads):
        for sub in ['', 'batches', 'submissions', 'chat', 'feedback', 'councils/minutes']:
            p = os.path.join(tmp_uploads, sub, basename) if sub else os.path.join(tmp_uploads, basename)
            if os.path.isfile(p):
                return send_from_directory(os.path.dirname(p), basename)

    base_uploads = os.path.join(app.root_path, 'static', 'uploads')
    
    # 1. Exact match under static/uploads
    direct_path = os.path.join(base_uploads, filename)
    if os.path.isfile(direct_path):
        return send_from_directory(base_uploads, filename)
        
    # Extract only the base name if filename had subfolder prefix
    basename = os.path.basename(filename)

    # 2. Check in static/uploads/batches
    batch_file = os.path.join(base_uploads, 'batches', basename)
    if os.path.isfile(batch_file):
        return send_from_directory(os.path.join(base_uploads, 'batches'), basename)

    # 3. Check in static/uploads/submissions
    sub_file = os.path.join(base_uploads, 'submissions', basename)
    if os.path.isfile(sub_file):
        return send_from_directory(os.path.join(base_uploads, 'submissions'), basename)

    # 4. Check in static/uploads/chat
    chat_file = os.path.join(base_uploads, 'chat', basename)
    if os.path.isfile(chat_file):
        return send_from_directory(os.path.join(base_uploads, 'chat'), basename)

    # 5. Check in root uploads
    root_uploads = os.path.join(app.root_path, 'uploads')
    if os.path.isfile(os.path.join(root_uploads, basename)):
        return send_from_directory(root_uploads, basename)

    from flask import abort
    abort(404)

@app.route('/<path:filename>')
def serve_static(filename):
    if os.path.exists('Models'):
        return send_from_directory('Models', filename)
    from flask import abort
    abort(404)

if __name__ == '__main__':
    from scripts.migrate_schema import migrate
    with app.app_context():
        if db.engine.dialect.name == 'sqlite':
            migrate(db.engine,db.metadata,apply=True)
        else:
            # Remote schemas must be updated through the reviewed migration,
            # never implicitly when somebody starts the development server.
            from sqlalchemy import inspect
            missing = sorted(set(db.metadata.tables) - set(inspect(db.engine).get_table_names()))
            if missing:
                raise RuntimeError('Database schema update required before startup. Missing tables: ' + ', '.join(missing))
    app.run(debug=os.getenv('FLASK_DEBUG') == '1', port=5000)
