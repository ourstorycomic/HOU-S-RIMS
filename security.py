"""Shared authentication and object authorization for every API boundary."""
import hmac
import os
import posixpath
from urllib.parse import urlsplit, unquote
from flask import abort, g, jsonify, request, session, redirect, url_for
from models import db, User, Topic, Group, GroupMember, Submission, Council, CouncilMember, Meeting, Batch

STAFF = {'faculty', 'admin'}

def safe_login_next(value):
    """Keep post-login destinations local, including after URL decoding."""
    if not isinstance(value, str) or not value or len(value) > 2048:
        return None
    checked = value
    for _ in range(5):
        if (checked != checked.strip() or not checked.startswith('/') or checked.startswith('//')
                or '\\' in checked or any(ord(char) < 32 or ord(char) == 127 for char in checked)):
            return None
        try:
            parts = urlsplit(checked)
        except ValueError:
            return None
        if parts.scheme or parts.netloc or posixpath.normpath(parts.path).rstrip('/').lower() in ('/login', '/logout'):
            return None
        decoded = unquote(checked)
        if decoded == checked:
            return value
        checked = decoded
    return None


def browser_file_navigation():
    """Identify document navigation, while API/XHR requests retain JSON errors."""
    if request.method != 'GET':
        return False
    endpoint = request.endpoint or ''
    filename = str((request.view_args or {}).get('filename', '')).replace('\\', '/')
    private_static = (endpoint == 'static' and posixpath.normpath(filename).casefold().startswith('uploads/'))
    private_static = private_static or request.path.casefold().startswith('/static/uploads/')
    if endpoint != 'submission_rounds.download_document' and not private_static:
        return False
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return False
    html = request.accept_mimetypes['text/html']
    if request.accept_mimetypes['application/json'] > html:
        return False
    mode = request.headers.get('Sec-Fetch-Mode')
    if mode:
        return mode == 'navigate'
    if request.headers.get('Sec-Fetch-Dest') in ('document', 'iframe'):
        return True
    return html > request.accept_mimetypes['application/json']


def current_user():
    return getattr(g, 'user', None)

def role():
    user = current_user()
    return (user.role or '').lower() if user else ''

def group_access(group, invited=False):
    user = current_user()
    if not user or not group:
        return False
    if role() in STAFF or user.id in (group.leader_id, group.mentor_id):
        return True
    statuses = ['accepted', 'joined'] + (['invited', 'pending'] if invited else [])
    return GroupMember.query.filter_by(group_id=group.id, student_id=user.id).filter(GroupMember.status.in_(statuses)).first() is not None

def topic_access(topic):
    user = current_user()
    if not user or not topic:
        return False
    return role() in STAFF or topic.mentor_id == user.id or group_access(topic.group) or (
        topic.council_id and CouncilMember.query.filter_by(council_id=topic.council_id, mentor_id=user.id).first() is not None)

def require_topic(topic_id, manage=False):
    topic = db.session.get(Topic, topic_id)
    if not topic:
        abort(404)
    if not topic_access(topic) or (manage and role() not in STAFF and topic.mentor_id != current_user().id):
        abort(403)
    return topic

def require_council(council_id):
    council = db.session.get(Council, council_id)
    if not council:
        abort(404)
    if role() not in STAFF and not CouncilMember.query.filter_by(council_id=council.id, mentor_id=current_user().id).first():
        if not any(topic_access(t) for t in council.topics):
            abort(403)
    return council

def install_security(app):
    @app.before_request
    def authorize():
        # Public assets do not need a session/database round trip. Keep upload
        # namespaces behind the exact same authentication checks as before.
        if request.endpoint == 'static' and request.method in ('GET','HEAD'):
            asset = posixpath.normpath(str((request.view_args or {}).get('filename','')).replace('\\','/')).casefold()
            if asset != 'uploads' and not asset.startswith('uploads/'):
                g.user = None
                return
        from input_validation import validate_request
        for value in (request.view_args or {}).values():
            if isinstance(value, int) and not 0 <= value <= 2_147_483_647:
                abort(404)
        g.user = db.session.get(User, session.get('user_id')) if session.get('user_id') else None
        if g.user:
            session['role'] = (g.user.role or '').lower()
        elif session.get('user_id'):
            session.clear()
        origin = request.headers.get('Origin')
        if request.method not in ('GET','HEAD','OPTIONS') and origin and urlsplit(origin).netloc != request.host:
            abort(403, description='Nguồn yêu cầu không hợp lệ.')
        # Flask's general static route also resolves dot segments and Windows is
        # case insensitive. Authorize the normalized namespace on both routes.
        static_name = (request.view_args or {}).get('filename', '')
        if request.endpoint == 'static':
            private_name = posixpath.normpath(static_name.replace('\\', '/'))
            is_private = private_name.casefold().startswith('uploads/')
            private_name = private_name[len('uploads/'):] if is_private else ''
        else:
            is_private = request.path.casefold().startswith('/static/uploads/')
            private_name = posixpath.normpath(request.path[len('/static/uploads/'):].replace('\\', '/')) if is_private else ''
        if is_private:
            if not g.user:
                if browser_file_navigation():
                    return redirect(url_for('auth.login', next=safe_login_next(request.full_path.rstrip('?'))))
                abort(401)
            filename = private_name.rsplit('/',1)[-1]
            from models import Message, DocumentTemplate
            namespace = private_name.split('/', 1)[0].casefold()
            if namespace == 'profile-evidence':
                from models import EvidenceFile
                from profile_evidence import private_access
                evidence_file=EvidenceFile.query.filter_by(storage_name=filename).first()
                if not evidence_file or not private_access(evidence_file.evidence.owner,g.user):abort(403)
            elif namespace == 'transcripts':
                owner = User.query.filter(User.transcript_url.endswith('/'+filename)).first()
                from profile_evidence import private_access
                if not owner or not private_access(owner,g.user):abort(403)
            elif namespace != 'avatars':
                submissions = Submission.query.filter((Submission.file_url.endswith('/'+filename)) | (Submission.feedback_file_url.endswith('/'+filename))).all()
                messages = Message.query.filter(Message.file_url.endswith('/'+filename)).all()
                councils = Council.query.filter((Council.minute_file_url.endswith('/'+filename)) | (Council.decision_file_url.endswith('/'+filename))).all()
                public_doc = Batch.query.filter(Batch.guidance_doc.contains(filename)).first() or DocumentTemplate.query.filter(DocumentTemplate.file_url.endswith('/'+filename)).first()
                allowed = role() in STAFF or public_doc or any(topic_access(s.topic) for s in submissions) or any(
                    m.sender_id==g.user.id or m.receiver_id==g.user.id or (m.group_id and group_access(db.session.get(Group,m.group_id))) for m in messages)
                if not allowed and namespace == 'chat':
                    from models import ResearchCommunityMessage
                    from research_community import can_access
                    shared_file = ResearchCommunityMessage.query.filter_by(file_url='/static/uploads/chat/'+filename).first()
                    allowed = bool(shared_file and can_access(g.user))
                if not allowed and councils:
                    allowed = any(any(topic_access(t) for t in c.topics) or CouncilMember.query.filter_by(council_id=c.id,mentor_id=g.user.id).first() for c in councils)
                if not allowed:
                    abort(403)
            return
        if not request.path.startswith('/api/'):
            return
        if request.method not in ('GET','HEAD','OPTIONS') and request.is_json and not isinstance(request.get_json(),dict):
            abort(400,description='Nội dung JSON phải là một đối tượng.')
        endpoint = request.endpoint or ''
        if endpoint in {'auth.api_login', 'auth_api.register', 'auth_api.login'}:
            validate_request()
            return
        if endpoint in ('notifications_api.trigger_deadline_reminders','notifications_api.deliver_mail'):
            expected = os.getenv('CRON_SECRET', '')
            provided = request.headers.get('Authorization', '').removeprefix('Bearer ')
            if expected and hmac.compare_digest(expected, provided):
                return
            if endpoint=='notifications_api.deliver_mail':
                return jsonify(error='Unauthorized'),401
        if not g.user:
            # JWT is an alternative API credential, never a client-supplied user id.
            if request.headers.get('Authorization', '').startswith('Bearer '):
                from flask_jwt_extended import verify_jwt_in_request, get_jwt_identity
                verify_jwt_in_request()
                g.user = User.query.filter_by(username=get_jwt_identity()).first()
                if g.user:
                    session.update(user_id=g.user.id, role=(g.user.role or '').lower())
            if not g.user:
                if browser_file_navigation():
                    return redirect(url_for('auth.login', next=safe_login_next(request.full_path.rstrip('?'))))
                return jsonify(error='Vui lòng đăng nhập.'), 401
        args = request.view_args or {}
        method = request.method
        prefix, _, name = endpoint.partition('.')
        if prefix in ('accounts','progress_rounds') and role() not in STAFF:
            abort(403)
        if prefix == 'slots_api' and name == 'create_slots' and role() != 'lecturer':
            abort(403)
        if prefix == 'slots_api' and name == 'book_slot' and role() != 'student':
            abort(403)
        if prefix == 'topics' and name == 'register_topic' and role() != 'student':
            abort(403)
        if prefix in {'batches', 'assignment_api'} and role() not in STAFF:
            if not (prefix == 'batches' and method == 'GET'):
                abort(403)
        if prefix == 'evaluation_api':
            if method != 'GET' and name != 'grade_topic' and role() not in STAFF:
                abort(403)
            if 'council_id' in args:
                require_council(args['council_id'])
        if prefix == 'notifications_api' and name == 'trigger_deadline_reminders' and role() not in STAFF:
            abort(403)
        if prefix == 'profile_api':
            if name == 'delete_user' and role() not in STAFF:
                abort(403)
            if name == 'update_profile' and args.get('user_id') != g.user.id and role() not in STAFF:
                abort(403)
        if prefix == 'progress_api' and 'topic_id' in args:
            require_topic(args['topic_id'], manage=method != 'GET')
        if prefix == 'topics' and 'topic_id' in args:
            resolved_topic_id=args['topic_id']
            if name=='update_topic_title' and resolved_topic_id==0:
                from input_validation import validate_field,identifier
                data=request.get_json(silent=True) or {}
                validate_field(data.get('group_id'),identifier('Nhóm'))
                resolved=Topic.query.filter_by(group_id=int(data['group_id'])).first()
                if not resolved:abort(404)
                resolved_topic_id=resolved.id
            if name == 'approve_topic':
                require_topic(resolved_topic_id, manage=True)
            elif name not in ('cancel_topic',):
                require_topic(resolved_topic_id)
        if prefix == 'submissions_api':
            sub = db.session.get(Submission, args.get('sub_id')) if 'sub_id' in args else None
            tid = args.get('topic_id') or (sub.topic_id if sub else None)
            if name == 'upload_file':
                try:
                    tid = int(request.form.get('topic_id', 0))
                except (ValueError, TypeError):
                    abort(400)
            if tid:
                topic = require_topic(tid, manage=name in ('review_submission', 'add_feedback'))
                if name == 'upload_file' and (role() != 'student' or not group_access(topic.group)):
                    abort(403)
            if 'sub_id' in args and not sub:
                abort(404)
        if prefix in ('chat_api', 'group_registration', 'groups') and 'group_id' in args:
            group = db.session.get(Group, args['group_id'])
            if not group:
                abort(404)
            if not group_access(group, invited=prefix == 'group_registration'):
                abort(403)
        if prefix == 'calendar_api' and ('meeting_id' in args or 'id' in args):
            meeting = db.session.get(Meeting, args.get('meeting_id') or args.get('id'))
            if not meeting:
                abort(404)
            if role() not in STAFF and meeting.organizer_id != g.user.id and not (
                meeting.topic and meeting.topic.mentor_id == g.user.id):
                if name != 'update_event_status' or not topic_access(meeting.topic):
                    abort(403)
        validate_request()

    @app.after_request
    def response_headers(response):
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'same-origin'
        if request.path.startswith('/api/') or request.path.startswith('/static/uploads/') or (session.get('user_id') and response.mimetype=='text/html'):
            response.headers['Cache-Control'] = 'no-store'
        return response
