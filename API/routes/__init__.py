"""
Routes package - API endpoints
Chứa các route handlers cho Flask app
"""
from API.routes.batches import batches_bp
from API.routes.topics import topics_bp, mentors_bp
from API.routes.groups import groups_bp
from API.routes.submissions import submissions_bp
from API.routes.documents import documents_bp
from API.routes.evaluation import evaluation_bp
from API.routes.progress import progress_bp
from API.routes.dashboard import dashboard_bp
from API.routes.auth import auth_bp
from API.routes.profile import profile_bp
from API.routes.calendar import calendar_bp
from API.routes.notifications import notifications_bp
from API.routes.chat import chat_bp
from API.routes.slots import slots_bp
from API.routes.assignment import assignment_bp

def init_api_routes(app):
    from API.routes.submission_rounds import submission_rounds_bp
    app.register_blueprint(submission_rounds_bp)
    from API.routes.profile_evidence import evidence_bp
    app.register_blueprint(evidence_bp)
    from API.routes.progress_rounds import progress_rounds_bp
    app.register_blueprint(progress_rounds_bp)
    from API.routes.accounts import accounts_bp
    app.register_blueprint(accounts_bp)
    app.register_blueprint(batches_bp)
    app.register_blueprint(topics_bp)
    app.register_blueprint(mentors_bp)
    app.register_blueprint(groups_bp)
    app.register_blueprint(submissions_bp)
    app.register_blueprint(documents_bp)
    app.register_blueprint(evaluation_bp)
    app.register_blueprint(progress_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(profile_bp)
    app.register_blueprint(calendar_bp)
    app.register_blueprint(notifications_bp)
    app.register_blueprint(chat_bp)
    app.register_blueprint(slots_bp)
    app.register_blueprint(assignment_bp)
