from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
from sqlalchemy.orm import validates

db = SQLAlchemy()

class UserSettings(db.Model):
    __tablename__ = 'user_settings'
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), primary_key=True)
    values_json = db.Column(db.Text, nullable=False, default='{}')

class AuditEvent(db.Model):
    __tablename__ = 'audit_events'
    id = db.Column(db.Integer, primary_key=True)
    actor_id = db.Column(db.Integer, nullable=True)
    action = db.Column(db.String(80), nullable=False)
    entity_type = db.Column(db.String(50), nullable=False)
    entity_id = db.Column(db.String(100), nullable=False)
    details_json = db.Column(db.Text, nullable=False, default='{}')
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

class OutgoingEmail(db.Model):
    __tablename__ = 'outgoing_emails'
    id = db.Column(db.Integer,primary_key=True)
    recipient = db.Column(db.String(120),nullable=False)
    subject = db.Column(db.String(255),nullable=False)
    payload_json = db.Column(db.Text,nullable=False)
    status = db.Column(db.String(20),nullable=False,default='pending',index=True)
    attempts = db.Column(db.Integer,nullable=False,default=0)
    available_at = db.Column(db.DateTime,nullable=False,default=datetime.utcnow)
    updated_at = db.Column(db.DateTime,nullable=False,default=datetime.utcnow)

class RevokedToken(db.Model):
    __tablename__ = 'revoked_tokens'
    jti = db.Column(db.String(64),primary_key=True)
    expires_at = db.Column(db.DateTime,nullable=False,index=True)

class MilestonePolicy(db.Model):
    __tablename__ = 'milestone_policies'
    milestone_id = db.Column(db.Integer, db.ForeignKey('milestones.id', ondelete='CASCADE'), primary_key=True)
    required = db.Column(db.Boolean, nullable=False, default=False)

class ProgressRound(db.Model):
    __tablename__ = 'progress_rounds'
    id = db.Column(db.Integer, primary_key=True)
    batch_id = db.Column(db.Integer, db.ForeignKey('batches.id'), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    deadline = db.Column(db.DateTime, nullable=False)
    required = db.Column(db.Boolean, nullable=False, default=True)
    description = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class RoundMilestone(db.Model):
    __tablename__ = 'round_milestones'
    __table_args__ = (db.UniqueConstraint('round_id', 'topic_id', name='uq_round_topic'),)
    id = db.Column(db.Integer, primary_key=True)
    round_id = db.Column(db.Integer, db.ForeignKey('progress_rounds.id'), nullable=False)
    topic_id = db.Column(db.Integer, db.ForeignKey('topics.id'), nullable=False)
    milestone_id = db.Column(db.Integer, db.ForeignKey('milestones.id'), nullable=False, unique=True)

class SubmissionRound(db.Model):
    __tablename__ = 'submission_rounds'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    batch_id = db.Column(db.Integer, db.ForeignKey('batches.id'), nullable=False, index=True)
    report_type = db.Column(db.String(20), nullable=False)
    faculty = db.Column(db.String(150))
    created_by_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    description = db.Column(db.Text, nullable=False, default='')
    content_requirements = db.Column(db.Text, nullable=False, default='')
    contact = db.Column(db.String(300), nullable=False, default='')
    opens_at = db.Column(db.DateTime, nullable=False)
    deadline = db.Column(db.DateTime, nullable=False)
    review_deadline = db.Column(db.DateTime)
    publication_at = db.Column(db.DateTime)
    status = db.Column(db.String(20), nullable=False, default='draft', index=True)
    review_flow = db.Column(db.String(30), nullable=False, default='mentor_faculty')
    required = db.Column(db.Boolean, nullable=False, default=True)
    allow_late = db.Column(db.Boolean, nullable=False, default=False)
    allow_resubmission = db.Column(db.Boolean, nullable=False, default=True)
    submitter_role = db.Column(db.String(20), nullable=False, default='members')
    file_requirements_json = db.Column(db.Text, nullable=False, default='[]')
    reminder_days_json = db.Column(db.Text, nullable=False, default='[3,1]')
    revision = db.Column(db.Integer, nullable=False, default=1)
    legacy_progress_round_id = db.Column(db.Integer, db.ForeignKey('progress_rounds.id'), unique=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    batch = db.relationship('Batch')
    targets = db.relationship('SubmissionRoundTarget', back_populates='round', cascade='all, delete-orphan')
    documents = db.relationship('SubmissionRoundDocument', back_populates='round', cascade='all, delete-orphan')

    @property
    def is_deleted(self):
        return self.status.startswith('deleted_')

    @property
    def lifecycle_status(self):
        # Keep the archived/cancelled distinction when removing a round from the list.
        return self.status.removeprefix('deleted_')

class SubmissionRoundTarget(db.Model):
    __tablename__ = 'submission_round_targets'
    __table_args__ = (db.UniqueConstraint('round_id', 'topic_id', name='uq_submission_round_topic'),)
    id = db.Column(db.Integer, primary_key=True)
    round_id = db.Column(db.Integer, db.ForeignKey('submission_rounds.id', ondelete='CASCADE'), nullable=False, index=True)
    topic_id = db.Column(db.Integer, db.ForeignKey('topics.id', ondelete='CASCADE'), nullable=False, index=True)
    milestone_id = db.Column(db.Integer, db.ForeignKey('milestones.id', ondelete='SET NULL'))
    extension_deadline = db.Column(db.DateTime)
    extension_reason = db.Column(db.Text)
    revision_deadline = db.Column(db.DateTime)
    round = db.relationship('SubmissionRound', back_populates='targets')
    topic = db.relationship('Topic', backref=db.backref('report_round_targets', cascade='all, delete-orphan'))

class SubmissionRoundDocument(db.Model):
    __tablename__ = 'submission_round_documents'
    id = db.Column(db.Integer, primary_key=True)
    round_id = db.Column(db.Integer, db.ForeignKey('submission_rounds.id', ondelete='CASCADE'), nullable=False, index=True)
    kind = db.Column(db.String(20), nullable=False)
    original_name = db.Column(db.String(255), nullable=False)
    storage_name = db.Column(db.String(100), nullable=False, unique=True)
    size_bytes = db.Column(db.Integer, nullable=False)
    revision = db.Column(db.Integer, nullable=False)
    active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    round = db.relationship('SubmissionRound', back_populates='documents')

class RoundSubmission(db.Model):
    __tablename__ = 'round_submissions'
    __table_args__ = (db.UniqueConstraint('round_id', 'topic_id', 'version', name='uq_round_submission_version'),)
    submission_id = db.Column(db.Integer, db.ForeignKey('submissions.id', ondelete='CASCADE'), primary_key=True)
    round_id = db.Column(db.Integer, db.ForeignKey('submission_rounds.id'), nullable=False, index=True)
    topic_id = db.Column(db.Integer, db.ForeignKey('topics.id', ondelete='CASCADE'), nullable=False)
    version = db.Column(db.Integer, nullable=False)
    is_late = db.Column(db.Boolean, nullable=False, default=False)
    configuration_revision = db.Column(db.Integer, nullable=False)
    requirements_snapshot_json = db.Column(db.Text, nullable=False)
    round = db.relationship('SubmissionRound')
    submission = db.relationship('Submission', backref=db.backref('round_link', uselist=False, cascade='all, delete-orphan'))

class SubmissionFile(db.Model):
    __tablename__ = 'submission_files'
    id = db.Column(db.Integer, primary_key=True)
    submission_id = db.Column(db.Integer, db.ForeignKey('submissions.id', ondelete='CASCADE'), nullable=False, index=True)
    requirement_key = db.Column(db.String(40), nullable=False)
    label = db.Column(db.String(150), nullable=False)
    original_name = db.Column(db.String(255), nullable=False)
    storage_name = db.Column(db.String(100), nullable=False, unique=True)
    size_bytes = db.Column(db.Integer, nullable=False)
    submission = db.relationship('Submission', backref=db.backref('additional_files', cascade='all, delete-orphan'))

class SubmissionRoundNotice(db.Model):
    __tablename__ = 'submission_round_notices'
    __table_args__ = (db.UniqueConstraint('round_id', 'user_id', 'event_key', name='uq_round_notice_recipient'),)
    id = db.Column(db.Integer, primary_key=True)
    round_id = db.Column(db.Integer, db.ForeignKey('submission_rounds.id', ondelete='CASCADE'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    event_key = db.Column(db.String(120), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

class User(db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    password_hash = db.Column(db.Text, nullable=False)
    full_name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    phone = db.Column(db.String(20), nullable=True)
    bio = db.Column(db.Text, nullable=True)
    role = db.Column(db.String(20), nullable=False) # Admin, Lecturer, Student
    student_id = db.Column(db.String(20), nullable=True)   # MSSV for students
    faculty = db.Column(db.String(100), nullable=True)      # faculty / department
    avatar_url = db.Column(db.Text, nullable=True)         # Profile avatar path
    transcript_url = db.Column(db.Text, nullable=True)     # Student academic transcript PDF/image
    dob = db.Column(db.String(20), nullable=True)          # Ngay sinh
    gender = db.Column(db.String(10), nullable=True)       # Gioi tinh (Nam/Nu)
    hometown = db.Column(db.String(100), nullable=True)    # Noi sinh / Que quan
    class_name = db.Column(db.String(50), nullable=True)   # Lop sinh hoat (VD: 2410A08KS)
    major = db.Column(db.String(100), nullable=True)       # Nganh / Chuyen nganh
    id_card = db.Column(db.String(30), nullable=True)      # So CMND/CCCD
    address = db.Column(db.String(255), nullable=True)     # Noi o hien nay
    gpa = db.Column(db.String(10), nullable=True)          # Diem GPA tich luy
    __table_args__ = (db.Index('uq_users_student_id',db.func.nullif(db.func.lower(db.func.trim(student_id)),''),unique=True),)
    
    @validates('role')
    def normalize_role(self,key,value):
        value=(value or '').lower()
        if value not in ('student','lecturer','faculty','admin'):
            raise ValueError('Vai trò không hợp lệ.')
        return value

    # Relationships
    topics_mentored = db.relationship('Topic', backref='mentor', lazy=True)
    group_memberships = db.relationship('GroupMember', backref='student', lazy=True)

    @property
    def password(self):
        return self.password_hash

    @password.setter
    def password(self, val):
        from werkzeug.security import generate_password_hash
        self.password_hash = generate_password_hash(val)

    @property
    def name(self):
        return self.full_name

    def to_dict(self):
        return {
            'id': self.id,
            'username': self.username,
            'role': self.role,
            'name': self.full_name,
            'full_name': self.full_name,
            'email': self.email,
            'bio': self.bio,
            'phone': self.phone,
            'student_id': self.student_id,
            'faculty': self.faculty,
            'avatar_url': self.avatar_url,
            'transcript_url': self.transcript_url,
            'dob': self.dob,
            'gender': self.gender,
            'hometown': self.hometown,
            'class_name': self.class_name,
            'major': self.major,
            'id_card': self.id_card,
            'address': self.address,
            'gpa': self.gpa
        }

class Batch(db.Model):
    __tablename__ = 'batches'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    type = db.Column(db.String(50), nullable=True, default='NCKH')
    start_date = db.Column(db.DateTime, nullable=True)
    end_date = db.Column(db.DateTime, nullable=True)
    submission_deadline = db.Column(db.DateTime, nullable=True)
    status = db.Column(db.String(20), default='active') # active, completed
    academic_year = db.Column(db.String(20), default='2025-2026')
    guidance_doc = db.Column(db.Text, nullable=True)
    description = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    topics = db.relationship('Topic', backref='batch', lazy=True)
    groups = db.relationship('Group', backref='batch', lazy=True)

class Group(db.Model):
    __tablename__ = 'groups'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=True, default='Nhóm NCKH')
    batch_id = db.Column(db.Integer, db.ForeignKey('batches.id'), nullable=True)
    leader_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    mentor_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    status = db.Column(db.String(30), default='draft') # 'draft', 'pending_mentor', 'approved', 'rejected'
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    leader = db.relationship('User', foreign_keys=[leader_id], backref='led_groups', lazy=True)
    mentor = db.relationship('User', foreign_keys=[mentor_id], backref='mentored_groups', lazy=True)
    members = db.relationship('GroupMember', backref='group', cascade='all, delete-orphan', lazy=True)
    topics = db.relationship('Topic', backref='group', lazy=True)

    @property
    def member_count(self):
        return len({self.leader_id} | {member.student_id for member in self.members if member.status in ('accepted','joined')})

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'batch_id': self.batch_id,
            'leader_id': self.leader_id,
            'member_count':self.member_count,
            'leader_name': self.leader.full_name if self.leader else None,
            'leader_student_id': self.leader.student_id if self.leader else (self.leader.username if self.leader else None),
            'mentor_id': self.mentor_id,
            'mentor_name': self.mentor.full_name if self.mentor else None,
            'mentor_faculty': self.mentor.faculty if self.mentor else None,
            'status': self.status,
            'created_at': self.created_at.strftime('%d/%m/%Y %H:%M') if self.created_at else None,
            'topic_id': self.topics[0].id if self.topics else None,
            'topic_title': self.topics[0].title if self.topics else None,
            'topic_status': self.topics[0].status if self.topics else None,
            'members': [m.to_dict() for m in self.members] if self.members else []
        }

class GroupMember(db.Model):
    __tablename__ = 'group_members'
    __table_args__ = (db.UniqueConstraint('group_id', 'student_id', name='uq_group_student'),)
    id = db.Column(db.Integer, primary_key=True)
    group_id = db.Column(db.Integer, db.ForeignKey('groups.id'), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    status = db.Column(db.String(20), default='invited') # 'invited', 'joined', 'declined', 'accepted', 'pending'

    def to_dict(self):
        return {
            'id': self.id,
            'group_id': self.group_id,
            'user_id': self.student_id,
            'student_id': self.student.student_id if self.student and self.student.student_id else (self.student.username if self.student else str(self.student_id)),
            'full_name': self.student.full_name if self.student else '',
            'email': self.student.email if self.student else '',
            'faculty': self.student.faculty if self.student else '',
            'status': self.status
        }

class Topic(db.Model):
    __tablename__ = 'topics'
    __table_args__ = (db.UniqueConstraint('group_id', 'batch_id', name='uq_group_batch_topic'),)
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)   # renamed from 'name'
    description = db.Column(db.Text, nullable=True)
    batch_id = db.Column(db.Integer, db.ForeignKey('batches.id'), nullable=True)
    mentor_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    group_id = db.Column(db.Integer, db.ForeignKey('groups.id'), nullable=True)
    council_id = db.Column(db.Integer, db.ForeignKey('councils.id'), nullable=True)
    presentation_time = db.Column(db.String(20), nullable=True)
    status = db.Column(db.String(20), default='pending') # pending, faculty_pending, approved, rejected
    field = db.Column(db.String(100), nullable=True) # Linh vuc NCKH
    defense_status = db.Column(db.String(50), default='pending') # pending, passed, failed
    defense_score = db.Column(db.Float, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    meetings = db.relationship('Meeting', backref='topic', lazy=True)
    milestones = db.relationship('Milestone', backref='topic', lazy=True)

    def council_report_readiness(self):
        from submission_rounds import council_report_readiness
        return council_report_readiness(self)

    def check_council_eligibility(self):
        readiness = self.council_report_readiness()
        return readiness['eligible'], readiness['reason']

class TopicRegistration(db.Model):
    __tablename__ = 'topic_registrations'
    id = db.Column(db.Integer, primary_key=True)
    topic_id = db.Column(db.Integer, db.ForeignKey('topics.id'), nullable=False)
    group_id = db.Column(db.Integer, db.ForeignKey('groups.id'), nullable=False)
    mentor_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    status = db.Column(db.String(20), default='pending')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

# For Bui Minh Thuan (Tasks 8-13)
class Meeting(db.Model):
    __tablename__ = 'meetings'
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)
    start_time = db.Column(db.DateTime, nullable=False)
    end_time = db.Column(db.DateTime, nullable=False)
    organizer_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    topic_id = db.Column(db.Integer, db.ForeignKey('topics.id'), nullable=True)
    status = db.Column(db.String(20), default='pending')  # pending, approved, rejected
    attachments = db.relationship('MeetingAttachment', backref='meeting', cascade='all, delete-orphan',
                                 order_by='MeetingAttachment.id')
    responses = db.relationship('MeetingResponse', backref='meeting', cascade='all, delete-orphan',
                               order_by='MeetingResponse.id')

    def to_dict(self):
        return {
            'id': self.id,
            'title': self.title,
            'description': self.description,
            'start_time': self.start_time.strftime('%Y-%m-%d %H:%M:%S') if self.start_time else None,
            'end_time': self.end_time.strftime('%Y-%m-%d %H:%M:%S') if self.end_time else None,
            'organizer_id': self.organizer_id,
            'topic_id': self.topic_id,
            'status': self.status
        }

class MeetingResponse(db.Model):
    __tablename__ = 'meeting_responses'
    id = db.Column(db.Integer, primary_key=True)
    meeting_id = db.Column(db.Integer, db.ForeignKey('meetings.id'), nullable=False, index=True)
    actor_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    status = db.Column(db.String(20), nullable=False)
    reason = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    actor = db.relationship('User')
    attachments = db.relationship('MeetingAttachment', backref='response')


class MeetingAttachment(db.Model):
    __tablename__ = 'meeting_attachments'
    id = db.Column(db.Integer, primary_key=True)
    meeting_id = db.Column(db.Integer, db.ForeignKey('meetings.id'), nullable=False, index=True)
    response_id = db.Column(db.Integer, db.ForeignKey('meeting_responses.id'), nullable=True)
    storage_name = db.Column(db.String(255), nullable=False, unique=True)
    file_name = db.Column(db.String(255), nullable=False)
    size = db.Column(db.Integer, nullable=False)


class Message(db.Model):
    __tablename__ = 'messages'
    id = db.Column(db.Integer, primary_key=True)
    sender_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    receiver_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    group_id = db.Column(db.Integer, db.ForeignKey('groups.id'), nullable=True)
    content = db.Column(db.Text, nullable=False)
    message_type = db.Column(db.String(20), default='text') # text, image, file, emoji, invitation
    file_url = db.Column(db.String(255), nullable=True)
    file_name = db.Column(db.String(255), nullable=True)
    meta_data = db.Column(db.String(500), nullable=True)  # JSON string for extra data (group_id for invitations)
    is_read = db.Column(db.Boolean, default=False)
    read_at = db.Column(db.DateTime, nullable=True)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

    sender = db.relationship('User', foreign_keys=[sender_id])

    def to_dict(self):
        return {
            'id': self.id,
            'user_id': self.sender_id,
            'sender_id': self.sender_id,
            'receiver_id': self.receiver_id,
            'group_id': self.group_id,
            'text': self.content,
            'content': self.content,
            'message_type': self.message_type,
            'file_url': self.file_url,
            'file_name': self.file_name,
            'is_read': self.is_read,
            'created_at': self.timestamp.strftime('%Y-%m-%d %H:%M:%S') if self.timestamp else None
        }

class PortalRevision(db.Model):
    __tablename__ = 'portal_revisions'
    id = db.Column(db.Integer, primary_key=True)
    revision = db.Column(db.BigInteger, nullable=False, default=0)


class ResearchCommunityMember(db.Model):
    __tablename__ = 'research_community_members'
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), primary_key=True)
    joined_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    last_read_message_id = db.Column(db.Integer, nullable=False, default=0)


class ResearchCommunityMessage(db.Model):
    __tablename__ = 'research_community_messages'
    id = db.Column(db.Integer, primary_key=True)
    sender_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    content = db.Column(db.Text, nullable=False)
    message_type = db.Column(db.String(20), nullable=False, default='text')
    file_url = db.Column(db.String(255))
    file_name = db.Column(db.String(255))
    timestamp = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    sender = db.relationship('User', foreign_keys=[sender_id])


class Notification(db.Model):
    __tablename__ = 'notifications'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    content = db.Column(db.Text, nullable=False)
    is_read = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

# For Le Van Dat (Tasks 14-20)
class Submission(db.Model):
    __tablename__ = 'submissions'
    id = db.Column(db.Integer, primary_key=True)
    topic_id = db.Column(db.Integer, db.ForeignKey('topics.id'), nullable=False)
    milestone_id = db.Column(db.Integer, db.ForeignKey('milestones.id'), nullable=True)
    uploader_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    file_url = db.Column(db.String(255), nullable=False)
    file_name = db.Column(db.String(255), nullable=True)
    type = db.Column(db.String(50), nullable=False) # 'outline', 'progress', 'final', 'slide'
    external_link = db.Column(db.String(500), nullable=True)
    notes = db.Column(db.Text, nullable=True)
    status = db.Column(db.String(30), default='submitted') # 'submitted', 'approved', 'revision_required'
    version = db.Column(db.Integer, default=1)
    reviewer_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    submitted_at = db.Column(db.DateTime, default=datetime.utcnow)
    feedback = db.Column(db.Text, nullable=True)
    feedback_at = db.Column(db.DateTime, nullable=True)
    feedback_file_url = db.Column(db.Text, nullable=True)
    feedback_file_name = db.Column(db.String(255), nullable=True)
    
    # Khoa (Faculty) Approval fields
    faculty_status = db.Column(db.String(30), default='pending') # 'pending', 'approved', 'revision_required'
    faculty_feedback = db.Column(db.Text, nullable=True)
    faculty_reviewed_at = db.Column(db.DateTime, nullable=True)
    faculty_reviewer_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)

    # Relationships
    milestone = db.relationship('Milestone', backref='submissions')
    uploader = db.relationship('User', foreign_keys=[uploader_id])
    reviewer = db.relationship('User', foreign_keys=[reviewer_id])
    faculty_reviewer = db.relationship('User', foreign_keys=[faculty_reviewer_id])
    topic = db.relationship('Topic', backref='submissions')

    @property
    def feedback_list(self):
        import json
        if not self.feedback: return []
        try:
            data = json.loads(self.feedback)
            if isinstance(data, list):
                return data
        except:
            pass
        notes = []
        blocks = self.feedback.split('\n\n--- ')
        for block in blocks:
            if ' ---\n' in block:
                time_part, text_part = block.split(' ---\n', 1)
                notes.append({'time': time_part, 'text': text_part.strip()})
            elif block.startswith('[') and '] ' in block:
                time_part = block[1:block.find('] ')]
                text_part = block[block.find('] ')+2:]
                notes.append({'time': time_part, 'text': text_part.strip()})
            else:
                time_part = self.feedback_at.strftime('%d/%m/%Y %H:%M') if self.feedback_at else ""
                notes.append({'time': time_part, 'text': block.strip()})
        return notes

    def to_dict(self):
        import os
        link = self.round_link
        import json
        snapshot = json.loads(link.requirements_snapshot_json) if link else None
        if isinstance(snapshot, list):
            snapshot = {'files': snapshot, 'documents': []}
        return {
            'id': self.id,
            'topic_id': self.topic_id,
            'milestone_id': self.milestone_id,
            'milestone_name': self.milestone.name if self.milestone else None,
            'uploader_id': self.uploader_id,
            'uploader_name': self.uploader.full_name if self.uploader else None,
            'file_url': f'/api/submissions/download/{self.id}',
            'file_name': self.file_name or (os.path.basename(self.file_url) if self.file_url else 'Tài liệu'),
            'type': self.type,
            'external_link': self.external_link,
            'notes': self.notes,
            'status': self.status or 'submitted',
            'version': link.version if link else self.version or 1,
            'round_id': link.round_id if link else None,
            'round_name': link.round.name if link else None,
            'review_flow': link.round.review_flow if link else 'mentor_faculty',
            'configuration_revision': link.configuration_revision if link else None,
            'requirements_snapshot': snapshot,
            'is_late': bool(link and link.is_late),
            'additional_files': [dict(id=file.id, label=file.label, name=file.original_name,
                url=f'/api/submission-rounds/files/{file.id}/download') for file in self.additional_files],
            'reviewer_id': self.reviewer_id,
            'reviewer_name': self.reviewer.full_name if self.reviewer else None,
            'feedback': self.feedback,
            'feedback_list': self.feedback_list,
            'feedback_at': self.feedback_at.strftime('%d/%m/%Y %H:%M') if self.feedback_at else None,
            'feedback_file_url': self.feedback_file_url,
            'feedback_file_name': self.feedback_file_name,
            'submitted_at': self.submitted_at.strftime('%d/%m/%Y %H:%M') if self.submitted_at else None,
            'submitted_at_iso': self.submitted_at.isoformat(timespec='minutes') if self.submitted_at else None,
            'faculty_status': self.faculty_status or 'pending',
            'faculty_feedback': self.faculty_feedback,
            'faculty_reviewed_at': self.faculty_reviewed_at.strftime('%d/%m/%Y %H:%M') if self.faculty_reviewed_at else None,
            'faculty_reviewer_name': self.faculty_reviewer.full_name if self.faculty_reviewer else None
        }

class DocumentTemplate(db.Model):
    __tablename__ = 'documents'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    file_url = db.Column(db.String(255), nullable=False)
    type = db.Column(db.String(50), nullable=True)

class Council(db.Model):
    __tablename__ = 'councils'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False)
    decision_number = db.Column(db.String(100), nullable=True)
    meeting_date = db.Column(db.Date, nullable=True)
    meeting_time = db.Column(db.Time, nullable=True)
    location = db.Column(db.String(255), nullable=True)
    decision_file_url = db.Column(db.Text, nullable=True)
    minute_file_url = db.Column(db.Text, nullable=True) # File scan bien ban cung (PDF/JPG)
    batch_id = db.Column(db.Integer, db.ForeignKey('batches.id'), nullable=False)
    established_date = db.Column(db.DateTime, default=datetime.utcnow)
    
    topics = db.relationship('Topic', backref='council', lazy=True)
    members = db.relationship('CouncilMember', backref='council', lazy=True)

    @property
    def grading_error(self):
        from business_rules import council_grading_error
        return council_grading_error(self)

class CouncilMember(db.Model):
    __tablename__ = 'council_members'
    __table_args__ = (db.UniqueConstraint('council_id', 'mentor_id', name='uq_council_member'),)
    id = db.Column(db.Integer, primary_key=True)
    council_id = db.Column(db.Integer, db.ForeignKey('councils.id'), nullable=False)
    mentor_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    role = db.Column(db.String(50), default='member') # president, secretary, member
    
    mentor = db.relationship('User', foreign_keys=[mentor_id])

class Rubric(db.Model):
    __tablename__ = 'rubrics'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    criteria_json = db.Column(db.Text, nullable=False)
    total_score = db.Column(db.Float, nullable=False)

class Evaluation(db.Model):
    __tablename__ = 'evaluations'
    __table_args__ = (db.UniqueConstraint('council_id', 'topic_id', 'evaluator_id', name='uq_independent_grade'),)
    id = db.Column(db.Integer, primary_key=True)
    council_id = db.Column(db.Integer, db.ForeignKey('councils.id'), nullable=False)
    topic_id = db.Column(db.Integer, db.ForeignKey('topics.id'), nullable=False)
    evaluator_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    rubric_id = db.Column(db.Integer, db.ForeignKey('rubrics.id'), nullable=False)
    score = db.Column(db.Float, nullable=False)
    criteria_scores = db.Column(db.Text, nullable=True) # JSON chi tiet diem tung tieu chi
    comments = db.Column(db.Text, nullable=True)
    
    evaluator = db.relationship('User', foreign_keys=[evaluator_id])

class Milestone(db.Model):
    __tablename__ = 'milestones'
    id = db.Column(db.Integer, primary_key=True)
    topic_id = db.Column(db.Integer, db.ForeignKey('topics.id'), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    deadline = db.Column(db.DateTime, nullable=False)
    description = db.Column(db.Text, nullable=True)
    status = db.Column(db.String(20), default='pending')

# Portfolio Models
class Skill(db.Model):
    __tablename__ = 'skills'
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    name = db.Column(db.String(100), nullable=False)

class Achievement(db.Model):
    __tablename__ = 'achievements'
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    name = db.Column(db.String(200), nullable=False)
    year = db.Column(db.String(20), nullable=True)
    achieved_on = db.Column(db.Date, nullable=True)
    description = db.Column(db.Text, nullable=True)

class Experience(db.Model):
    __tablename__ = 'experiences'
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    project_name = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(100), nullable=True)
    duration = db.Column(db.String(100), nullable=True)
    description = db.Column(db.Text, nullable=True)

class ProfileEvidence(db.Model):
    __tablename__ = 'profile_evidence'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False,index=True)
    kind = db.Column(db.String(30),nullable=False)
    item_id = db.Column(db.Integer,nullable=True)
    version = db.Column(db.Integer,nullable=False,default=1)
    is_current = db.Column(db.Boolean,nullable=False,default=True,index=True)
    issuer = db.Column(db.String(200),nullable=False)
    reference_code = db.Column(db.String(150),nullable=True)
    source_url = db.Column(db.String(1000),nullable=True)
    source_urls = db.Column(db.JSON, nullable=True)
    claim_json = db.Column(db.Text,nullable=False,default='{}')
    status = db.Column(db.String(20),nullable=False,default='evidenced',index=True)
    review_requested = db.Column(db.Boolean,nullable=False,default=False,index=True)
    scoring_eligible = db.Column(db.Boolean,nullable=False,default=False)
    rule_reference = db.Column(db.String(1000),nullable=True)
    submitted_at = db.Column(db.DateTime,nullable=False,default=datetime.utcnow)
    reviewer_id = db.Column(db.Integer,db.ForeignKey('users.id'),nullable=True)
    reviewed_at = db.Column(db.DateTime,nullable=True)
    review_method = db.Column(db.String(30),nullable=True)
    review_reference = db.Column(db.String(1000),nullable=True)
    review_note = db.Column(db.Text,nullable=True)
    owner = db.relationship('User',foreign_keys=[user_id])
    reviewer = db.relationship('User',foreign_keys=[reviewer_id])
    files = db.relationship('EvidenceFile',backref='evidence',lazy=True,cascade='all, delete-orphan')
    reviews = db.relationship('EvidenceReview',backref='evidence',lazy=True,order_by='EvidenceReview.id')

class EvidenceFile(db.Model):
    __tablename__ = 'evidence_files'
    id = db.Column(db.Integer,primary_key=True)
    evidence_id = db.Column(db.Integer,db.ForeignKey('profile_evidence.id',ondelete='CASCADE'),nullable=False,index=True)
    storage_name = db.Column(db.String(100),unique=True,nullable=False)
    original_name = db.Column(db.String(255),nullable=False)
    mime_type = db.Column(db.String(80),nullable=False)
    size_bytes = db.Column(db.Integer,nullable=False)

class EvidenceReview(db.Model):
    __tablename__ = 'evidence_reviews'
    id = db.Column(db.Integer,primary_key=True)
    evidence_id = db.Column(db.Integer,db.ForeignKey('profile_evidence.id'),nullable=False,index=True)
    actor_id = db.Column(db.Integer,db.ForeignKey('users.id'),nullable=False)
    action = db.Column(db.String(30),nullable=False)
    method = db.Column(db.String(30),nullable=True)
    reference = db.Column(db.String(1000),nullable=True)
    reason = db.Column(db.Text,nullable=False)
    created_at = db.Column(db.DateTime,nullable=False,default=datetime.utcnow)
    actor = db.relationship('User',foreign_keys=[actor_id])

class Progress(db.Model):
    __tablename__ = 'progresses'
    id = db.Column(db.Integer, primary_key=True)
    milestone_id = db.Column(db.Integer, db.ForeignKey('milestones.id'), nullable=False)
    percentage = db.Column(db.Integer, default=0)
    notes = db.Column(db.Text, nullable=True)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

# Lịch hẹn nội bộ của giảng viên. Tác giả: Le Van Dat.
class AvailabilitySlot(db.Model):
    __tablename__ = 'availability_slots'
    id = db.Column(db.Integer, primary_key=True)
    lecturer_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    start_time = db.Column(db.DateTime, nullable=False, index=True)
    end_time = db.Column(db.DateTime, nullable=False)
    location = db.Column(db.String(255), nullable=True)   # phong / link online
    note = db.Column(db.String(255), nullable=True)
    status = db.Column(db.String(20), default='open', nullable=False)  # open, booked
    # Thong tin dat lich (khi status == 'booked')
    group_id = db.Column(db.Integer, db.ForeignKey('groups.id'), nullable=True)
    booked_by_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    booked_at = db.Column(db.DateTime, nullable=True)
    meeting_id = db.Column(db.Integer, db.ForeignKey('meetings.id'), nullable=True)  # lich hien tren Calendar
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    lecturer = db.relationship('User', foreign_keys=[lecturer_id])
    booked_by = db.relationship('User', foreign_keys=[booked_by_id])
    group = db.relationship('Group', foreign_keys=[group_id])

    def to_dict(self):
        return {
            'id': self.id,
            'lecturer_id': self.lecturer_id,
            'lecturer_name': self.lecturer.full_name if self.lecturer else None,
            'start_time': self.start_time.strftime('%Y-%m-%d %H:%M'),
            'end_time': self.end_time.strftime('%Y-%m-%d %H:%M'),
            'date': self.start_time.strftime('%Y-%m-%d'),
            'start': self.start_time.strftime('%H:%M'),
            'end': self.end_time.strftime('%H:%M'),
            'location': self.location,
            'note': self.note,
            'status': self.status,
            'group_id': self.group_id,
            'group_name': self.group.name if self.group else None,
            'booked_by_id': self.booked_by_id,
            'booked_by_name': self.booked_by.full_name if self.booked_by else None,
        }
