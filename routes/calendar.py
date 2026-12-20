from flask import Blueprint, request, jsonify
from models import db, Meeting

calendar_bp = Blueprint('calendar_bp', __name__, url_prefix='/api/calendar')

@calendar_bp.route('/meetings', methods=['POST'])
def create_meeting():
    # Compatibility route with the same validated contract as /events.
    from API.routes.calendar import create_event
    data = request.get_json(silent=True) or {}
    if 'date_time' in data and 'start_time' not in data:
        from datetime import datetime, timedelta
        try:
            start = datetime.fromisoformat(data['date_time'])
        except (ValueError, TypeError):
            return jsonify(error='Ngày giờ không hợp lệ.'), 400
        data.update(title=data.get('title') or 'Lịch hẹn NCKH', start_time=start.isoformat(timespec='minutes'),
                    end_time=(start+timedelta(minutes=30)).isoformat(timespec='minutes'))
    return create_event()
