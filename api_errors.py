from flask import abort, current_app
from werkzeug.exceptions import HTTPException
from sqlalchemy.exc import IntegrityError
from models import db

def classify_error(error):
    """Keep expected input/conflict errors out of generic HTTP 500 responses."""
    db.session.rollback()
    if isinstance(error, HTTPException):
        raise error
    if isinstance(error, (ValueError, TypeError, KeyError)):
        abort(400, description=str(error))
    if isinstance(error, IntegrityError):
        abort(409, description='Dữ liệu trùng hoặc đang được sử dụng. Vui lòng tải lại và kiểm tra.')
    current_app.logger.exception('Unhandled API operation failure')
    abort(500)
