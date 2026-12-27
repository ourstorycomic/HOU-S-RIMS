"""Thống kê tải hướng dẫn và xếp hạng giảng viên phù hợp với đề tài.

Điểm gợi ý kết hợp bộ môn và từ khóa hướng nghiên cứu. Số đề tài được tính
trong năm học, bỏ qua đề tài bị từ chối và đợt đã ẩn. Chỉ tiêu cá nhân đọc từ
UserSettings; khi chưa thiết lập, dùng MENTOR_MAX_TOPICS (mặc định 5).
"""
import os
import json
import re
import unicodedata

from sqlalchemy import func
from models import db, User, Topic, Batch, UserSettings
from business_rules import lecturer_research_interests, mentor_quota, settings_for
from faculty_scope import is_cntt, normalize_department
from communications import plain

MAX_TOPICS_PER_MENTOR = int(os.getenv('MENTOR_MAX_TOPICS', '5'))
SAME_DEPT_BONUS = 3


# Text normalization and keyword matching.
def normalize(text):
    """Chữ thường, bỏ dấu tiếng Việt, gọn khoảng trắng."""
    s = plain(text).lower().replace('đ', 'd')
    s = unicodedata.normalize('NFD', s)
    s = ''.join(c for c in s if unicodedata.category(c) != 'Mn')
    return re.sub(r'\s+', ' ', s).strip()


def keywords(text):
    """'Học máy, IoT; Blockchain' -> {'hoc may', 'iot', 'blockchain'}"""
    parts = re.split(r'[,;/|\n]+', plain(text))
    result = {k for k in (normalize(p) for p in parts) if len(k) >= 2}
    concepts = {
        'ai':('ai','tri tue nhan tao','hoc may','machine learning','deep learning'),
        'nlp':('nlp','xu ly ngon ngu','natural language'),
        'vision':('computer vision','thi giac may tinh','xu ly anh'),
        'web':('web','website','front-end','react','vue'),
        'iot':('iot','internet of things','van vat ket noi'),
        'data':('data science','khoa hoc du lieu','khai pha du lieu'),
        'software':('software engineering','cong nghe phan mem','ky nghe phan mem'),
        'security':('cybersecurity','an toan thong tin','bao mat'),
    }
    normalized=normalize(text)
    for concept,aliases in concepts.items():
        if any(_in_text(a,normalized) for a in aliases):result.add(concept)
    return result


def _in_text(keyword, normalized_text):
    """Khớp nguyên từ (tránh 'ai' khớp nhầm trong 'hai')."""
    return re.search(r'(?<!\w)' + re.escape(keyword) + r'(?!\w)', normalized_text) is not None


def get_department(user, settings=None):
    """
    Xác định Bộ môn chuyên môn cụ thể của Giảng viên.
    Nếu faculty là Bộ môn cụ thể (khác Khoa CNTT chung), trả về tên bộ môn đó.
    Khi chưa khai báo bộ môn cụ thể, ước lượng từ hướng nghiên cứu (bio).
    Kết quả phân loại này không thay thế thông tin tổ chức do Khoa quản lý.
    """
    if not user:
        return 'Bộ môn Công nghệ phần mềm'
    settings = settings_for(user.id) if settings is None else settings
    if settings.get('department'):
        return 'Bộ môn ' + settings['department']
    fac = (user.faculty or '').strip()
    if fac and not is_cntt(fac):
        try:
            return 'Bộ môn ' + normalize_department(fac)
        except ValueError:
            pass

    bio = (plain(user.bio) + ' ' + (user.full_name or '')).lower()
    if any(k in bio for k in ['an toan', 'an toàn', 'bao mat', 'bảo mật', 'mat ma', 'mật mã', 'giau tin', 'giấu tin', 'ma doc', 'mã độc', 'nhung', 'nhúng', 'iot']):
        return 'Bộ môn Mạng & An toàn thông tin'
    if any(k in bio for k in ['phan mem', 'phần mềm', 'saas', 'front-end', 'react', 'chuyen doi so', 'chuyển đổi số', 'qr code', 'mobile', 'web design']):
        return 'Bộ môn Công nghệ phần mềm'
    if any(k in bio for k in ['he thong thong tin', 'hệ thống thông tin', 'thuong mai dien tu', 'thương mại điện tử', 'database', 'cơ sở dữ liệu']):
        return 'Bộ môn Hệ thống thông tin'
    return 'Bộ môn Khoa học máy tính'


def match_info(ref_dept, ref_keywords, topic_text, cand_dept, cand_bio):
    """Trả về (score, same_dept, matched_keywords)."""
    same_dept = bool(ref_dept) and normalize(cand_dept) == normalize(ref_dept)
    topic_norm = normalize(topic_text)
    matched = sorted(k for k in keywords(cand_bio)
                     if k in ref_keywords or _in_text(k, topic_norm))
    score = (SAME_DEPT_BONUS if same_dept else 0) + len(matched)
    return score, same_dept, matched


RESEARCH_FIELDS = {
    'Công nghệ phần mềm': ('software', 'web', 'mobile', 'kiểm thử', 'saas', 'devops'),
    'Hệ thống thông tin': ('hệ thống thông tin', 'database', 'cơ sở dữ liệu', 'gis', 'mis'),
    'Mạng máy tính & An toàn thông tin': ('security', 'mạng máy tính', 'network', 'iot', 'nhúng'),
    'Trí tuệ nhân tạo & Khoa học dữ liệu': ('ai', 'data', 'nlp', 'vision', 'học sâu', 'học máy'),
    'Khoa học máy tính': ('khoa học máy tính', 'computer science', 'thuật toán', 'tối ưu'),
    'Đồ họa đa phương tiện': ('đa phương tiện', 'multimedia', 'đồ họa', 'ui/ux', 'game', '3d'),
}


def topic_research_field(topic):
    """Topic.field is a research direction, never the student's degree/major."""
    field = (getattr(topic, 'field', '') or '').strip()
    if normalize(field) not in ('', 'ky thuat & cong nghe', 'ky thuat va cong nghe', 'cong nghe thong tin'):
        return field
    # Old registrations put the broad domain in field and mislabeled the chosen
    # direction in their description. Recover only known direction values.
    description = plain(getattr(topic, 'description', '') or '')
    for direction in RESEARCH_FIELDS:
        if re.search(r'(?:Chuyên ngành|Hướng nghiên cứu)\s*:\s*' + re.escape(direction) + r'(?=\s*(?:Lĩnh vực|\||$))', description, re.I):
            return direction
    return ''


def research_fit(field, interests):
    """Match declared research interests; department, degree and name are excluded."""
    candidate = keywords(', '.join(interests or []))
    wanted = keywords(field)
    for direction, aliases in RESEARCH_FIELDS.items():
        if normalize(direction) == normalize(field):
            for alias in aliases:
                wanted.update(keywords(alias))
    matched = sorted(wanted & candidate)
    text = normalize(', '.join(interests or []))
    matched += [word for word in sorted(wanted) if word not in matched and _in_text(word, text)]
    return {'matches_research': bool(matched), 'matched_keywords': matched,
            'research_field': field, 'research_interests': interests or []}


# Database queries and mentor ranking.
def _is_lecturer():
    return func.lower(User.role) == 'lecturer'


def mentor_loads(academic_year):
    """{mentor_id: {'total': n, 'approved': n, 'pending': n}} trong năm học."""
    rows = (db.session.query(Topic.mentor_id, Topic.status, func.count(Topic.id))
            .join(Batch, Batch.id == Topic.batch_id)
            .filter(Batch.academic_year == academic_year, Batch.status != 'hidden',
                    Topic.mentor_id.isnot(None), Topic.status != 'rejected')
            .group_by(Topic.mentor_id, Topic.status).all())
    loads = {}
    for mid, status, n in rows:
        d = loads.setdefault(mid, {'total': 0, 'approved': 0, 'pending': 0})
        d['total'] += n
        d['approved' if status == 'approved' else 'pending'] += n
    return loads


def _load_of(loads, mentor_id):
    return loads.get(mentor_id, {'total': 0, 'approved': 0, 'pending': 0})


def _settings_for(users):
    ids = [user.id for user in users]
    return {row.user_id:json.loads(row.values_json) for row in
            UserSettings.query.filter(UserSettings.user_id.in_(ids)).all()} if ids else {}


def mentor_stats(academic_year):
    """Thống kê tải hướng dẫn của mọi giảng viên (cho panel 'Thống kê')."""
    loads = mentor_loads(academic_year)
    users = User.query.filter(_is_lecturer()).order_by(User.full_name).all()
    settings = _settings_for(users)
    out = []
    for u in users:
        l = _load_of(loads, u.id)
        quota = mentor_quota(u, settings.get(u.id, {}))
        out.append({'id': u.id, 'full_name': u.full_name, 'faculty': u.faculty,
                    'department': get_department(u, settings.get(u.id, {})),
                    'current_topics': l['total'], 'approved': l['approved'],
                    'pending': l['pending'], 'quota': quota,
                    'available': l['total'] < quota})
    return out


def suggest_mentors(topic, academic_year, include_all=False):
    """
    Danh sách GV có thể nhận đề tài `topic` thay cho GV hiện tại.
    Mặc định chỉ trả GV cùng chuyên môn; include_all=True trả tất cả (kèm cờ same_specialty).
    Sắp xếp: còn chỗ trước -> điểm cao -> ít đề tài -> theo tên.
    """
    users = User.query.filter(_is_lecturer()).all()
    ref = db.session.get(User, topic.mentor_id) if topic.mentor_id else None
    settings = _settings_for(users + ([ref] if ref else []))
    ref_settings = settings.get(ref.id, {}) if ref else {}
    ref_dept_name = get_department(ref, ref_settings) if ref else ''
    ref_dept = normalize(ref_dept_name)
    field = topic_research_field(topic)
    # When no direction was recorded, use the proposal, never the old mentor's bio.
    field = field or f'{topic.title or ""} {plain(topic.description or "")}'
    loads = mentor_loads(academic_year)

    result = []
    for u in users:
        if ref and u.id == ref.id:
            continue
        user_settings = settings.get(u.id, {})
        cand_dept_name = get_department(u, user_settings)
        cand_dept = normalize(cand_dept_name)
        interests = lecturer_research_interests(u, user_settings)
        fit = research_fit(field, interests)
        same_dept = bool(ref_dept) and cand_dept == ref_dept
        matched = fit['matched_keywords']
        score = len(matched)
        same_specialty = fit['matches_research']
        if not same_specialty and not include_all:
            continue
        l = _load_of(loads, u.id)
        quota = mentor_quota(u, user_settings)
        result.append({
            'id': u.id, 'full_name': u.full_name, 'email': u.email, 'faculty': u.faculty,
            'department': cand_dept_name,
            'ref_department': ref_dept_name,
            'bio': plain(u.bio), 'same_department': same_dept, 'matched_keywords': matched,
            'research_interests': interests,
            'research_field': topic_research_field(topic), 'matches_research': same_specialty,
            'same_specialty': same_specialty, 'score': score,
            'current_topics': l['total'], 'approved': l['approved'], 'pending': l['pending'],
            'quota': quota, 'available': l['total'] < quota,
        })
    result.sort(key=lambda m: (not m['matches_research'], not m['available'], -m['score'], m['current_topics'], m['full_name'] or '', m['id']))
    return result
