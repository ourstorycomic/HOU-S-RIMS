"""Validate request field types and storage limits before business operations run."""
from dataclasses import dataclass
import math
import re


@dataclass(frozen=True)
class Rule:
    kind: str
    label: str
    maximum: int | None = None
    minimum: int = 0
    blank: bool = True
    nullable: bool = True
    rich: bool = False
    item: object = None
    choices: tuple = ()
    unique: bool = False


def text(label, maximum, *, required=False, rich=False):
    return Rule('text', label, maximum=maximum, blank=not required, nullable=not required, rich=rich)


def identifier(label, *, optional=False, zero=False):
    return Rule('integer', label, maximum=2_147_483_647, minimum=0 if zero else 1,
                blank=optional, nullable=optional)


def integer(label, minimum, maximum):
    return Rule('integer', label, minimum=minimum, maximum=maximum, blank=False, nullable=False)


def boolean(label, *, allow_text=False):
    choices = ('true','false','1','0','yes','no') if allow_text else ()
    return Rule('boolean', label, blank=False, nullable=False, choices=choices)


def collection(label, item=None, maximum=None, *, minimum=0, unique=False):
    return Rule('list', label, item=item, maximum=maximum, minimum=minimum, nullable=False, unique=unique)


def enum(label, choices):
    return Rule('enum', label, choices=tuple(choices), blank=False, nullable=False)


def validate_field(value, rule):
    if value is None:
        if rule.nullable:
            return
        raise ValueError(f'{rule.label} không được để trống.')
    if value == '' and rule.blank:
        return
    if rule.kind == 'text':
        if not isinstance(value, str):
            raise ValueError(f'{rule.label} phải là văn bản.')
        if not rule.blank and not value.strip():
            raise ValueError(f'{rule.label} không được để trống.')
        if rule.rich:
            from communications import plain
            content = plain(value)
        else:
            content = value.strip()
        if not rule.blank and not content:
            raise ValueError(f'{rule.label} không được để trống.')
        if rule.maximum is not None and len(content) > rule.maximum:
            raise ValueError(f'{rule.label} tối đa {rule.maximum} ký tự.')
    elif rule.kind == 'integer':
        whole_number = isinstance(value,float) and math.isfinite(value) and value.is_integer()
        if isinstance(value, bool) or not (isinstance(value,int) or whole_number or isinstance(value,str) and re.fullmatch(r'[+-]?[0-9]+',value.strip())):
            raise ValueError(f'{rule.label} phải là số nguyên.')
        number = int(value)
        if not rule.minimum <= number <= rule.maximum:
            raise ValueError(f'{rule.label} phải từ {rule.minimum} đến {rule.maximum}.')
    elif rule.kind == 'boolean':
        if not isinstance(value, bool) and not (isinstance(value,str) and value.strip().lower() in rule.choices):
            raise ValueError(f'{rule.label} phải là giá trị đúng hoặc sai.')
    elif rule.kind == 'list':
        if not isinstance(value, list):
            raise ValueError(f'{rule.label} phải là danh sách.')
        if rule.maximum is not None and len(value) > rule.maximum:
            raise ValueError(f'{rule.label} tối đa {rule.maximum} mục.')
        if len(value) < rule.minimum:
            raise ValueError(f'{rule.label} cần ít nhất {rule.minimum} mục.')
        if rule.item:
            for item in value:
                validate_field(item, rule.item)
        if rule.unique:
            keys = [int(item) if rule.item and rule.item.kind=='integer' else item for item in value]
            if len(keys) != len(set(keys)):
                raise ValueError(f'{rule.label} không được trùng lặp.')
    elif rule.kind == 'enum':
        if not isinstance(value, str) or value not in rule.choices:
            raise ValueError(f'{rule.label} không hợp lệ.')
    elif rule.kind == 'year':
        if isinstance(value,bool) or not isinstance(value,(str,int)):
            raise ValueError(f'{rule.label} phải là năm gồm bốn chữ số.')
    elif rule.kind == 'council_topic':
        validate_field(value.get('id') if isinstance(value,dict) else value, identifier(rule.label))
    elif rule.kind == 'object':
        if not isinstance(value,dict):
            raise ValueError(f'{rule.label} phải là một đối tượng.')
    elif rule.kind == 'history_item':
        if not isinstance(value,dict) or value.get('role') not in ('user','assistant'):
            raise ValueError('Vai trò trong lịch sử hội thoại không hợp lệ.')
        validate_field(value.get('content'),text('Nội dung lịch sử',10000,required=True))
    elif rule.kind == 'student_reference':
        if isinstance(value,int) and not isinstance(value,bool):
            validate_field(value,identifier(rule.label))
        else:
            validate_field(value,text(rule.label,50,required=True))
    elif rule.kind == 'phone':
        validate_field(value,text(rule.label,20))
        value = value.strip()
        if value and (not re.fullmatch(r'[+0-9 ()-]{8,20}',value)
                      or not 8 <= len(re.sub(r'\D','',value)) <= 15
                      or '+' in value[1:] or value[0] not in '+(0123456789'
                      or value.count('(') != value.count(')')):
            raise ValueError('Số điện thoại không hợp lệ.')
    elif rule.kind == 'email':
        validate_field(value,text(rule.label,120,required=True))
        value = value.strip()
        if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',value):
            raise ValueError('Email không hợp lệ.')
        local,host = value.rsplit('@',1)
        try:
            labels = host.encode('idna').decode('ascii').split('.')
        except UnicodeError:
            raise ValueError('Email không hợp lệ.') from None
        if local.startswith('.') or local.endswith('.') or '..' in local or any(
                not re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?',label) for label in labels):
            raise ValueError('Email không hợp lệ.')
    elif rule.kind == 'rubric_criteria':
        import json
        rows = json.loads(value) if isinstance(value,str) else value
        if not isinstance(rows,list) or not rows:
            raise ValueError('Cần danh sách tiêu chí rubric.')
        for row in rows:
            if not isinstance(row,dict):
                raise ValueError('Mỗi tiêu chí phải gồm mã, tên và điểm tối đa.')
            code = row.get('id')
            if isinstance(code,bool) or not isinstance(code,(str,int)) or not str(code).strip() or len(str(code))>100:
                raise ValueError('Mã tiêu chí không hợp lệ.')
            validate_field(row.get('name'),text('Tên tiêu chí',300,required=True))
            if 'desc' in row:
                validate_field(row['desc'],text('Mô tả tiêu chí',2000))
    elif rule.kind == 'plot':
        if not isinstance(value,dict):
            raise ValueError('Thông tin biểu đồ không hợp lệ.')
        columns = value.get('cols')
        if columns is None:
            columns = [value['col']] if 'col' in value else []
        validate_field(columns,COLUMNS)
        if 'show_pct' in value:
            validate_field(value['show_pct'],boolean('Hiển thị tỷ lệ'))
        if 'type' in value:
            from API.main import CHART_MAP
            if not isinstance(value['type'],str) or value['type'] not in CHART_MAP:
                raise ValueError('Loại biểu đồ không hợp lệ.')


def validate_json_values(value):
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError('Giá trị số phải hữu hạn.')
    if isinstance(value, str) and '\x00' in value:
        raise ValueError('Nội dung chứa ký tự NUL không hợp lệ.')
    if isinstance(value,str) and any(0xD800 <= ord(character) <= 0xDFFF for character in value):
        raise ValueError('Nội dung chứa ký tự Unicode không hợp lệ.')
    if isinstance(value, dict):
        for key, item in value.items():
            validate_json_values(key)
            validate_json_values(item)
    elif isinstance(value, list):
        for item in value:
            validate_json_values(item)


def validate_document(data):
    """Validate nested tables and pictures before constructing a Word document."""
    kind = data.get('stats_type')
    stats = data.get('stats_data')
    if kind and kind not in ('descriptive','chi2','anova','reliability','correlation','regression'):
        raise ValueError('Loại thống kê trong báo cáo không hợp lệ.')
    if kind and stats:
        row_keys = {'descriptive':('stats',('column','n','mean','median','std','min','max','skewness','kurtosis')),
                    'anova':('group_stats',('group','n','mean','std')),
                    'regression':('coefficients',('variable','coefficient','std_err','p_value','sig')),
                    'reliability':('item_diagnostics',('column',))}
        if kind in row_keys:
            key,required = row_keys[kind]
            rows = stats.get(key,[])
        else:
            columns = stats.get('columns',[])
            if not isinstance(columns,list) or not columns or any(not isinstance(column,(str,int,float)) or isinstance(column,bool) for column in columns):
                raise ValueError('Danh sách cột trong bảng thống kê không hợp lệ.')
            rows = stats.get('matrix',[])
            required = ('row',) if kind=='chi2' else ('column',)
        if not isinstance(rows,list) or any(not isinstance(row,dict) or any(key not in row for key in required) for row in rows):
            raise ValueError('Các dòng trong bảng thống kê thiếu dữ liệu hoặc sai cấu trúc.')
        if kind=='chi2' and not isinstance(stats.get('col1'),str):
            raise ValueError('Tên biến trong bảng kiểm định không hợp lệ.')
        if kind=='reliability' and not isinstance(stats.get('interpretation_note',''),str):
            raise ValueError('Ghi chú thống kê phải là văn bản.')
    image = data.get('image')
    if image:
        import base64
        from storage import avatar_png
        try:
            encoded = image.split(',',1)[-1]
            raw = base64.b64decode(encoded,validate=True)
            normalized = avatar_png(raw)
        except (ValueError,TypeError) as error:
            raise ValueError('Ảnh biểu đồ phải là ảnh PNG/JPEG/WEBP hợp lệ, tối đa 5 MB.') from error
        data['image'] = base64.b64encode(normalized).decode('ascii')


PROFILE_FIELDS = {
    'full_name': text('Họ và tên',100,required=True), 'email': Rule('email','Email',nullable=False,blank=False),
    'phone': Rule('phone','Số điện thoại'), 'bio': text('Giới thiệu',5000,rich=True),
    'faculty': text('Đơn vị quản lý',100), 'gender': Rule('enum','Giới tính',choices=('', 'Nam','Nữ','Khác')),
    'hometown': text('Quê quán',100), 'class_name': text('Lớp',50), 'major': text('Chuyên ngành',100),
    'id_card': text('Số giấy tờ',30), 'address': text('Địa chỉ',255), 'dob': text('Ngày sinh',10),
    'quota': integer('Chỉ tiêu hướng dẫn',1,50), 'degree': text('Học vị',50),
    'research_directions': collection('Hướng nghiên cứu',text('Hướng nghiên cứu',120,required=True),20),
}
SOURCE_FIELDS = {'issuer':text('Đơn vị cấp',200), 'reference_code':text('Mã chứng nhận',150)}
ACHIEVEMENT_FIELDS = {**SOURCE_FIELDS, 'name':text('Tên thành tích',200,required=True),
                      'description':text('Mô tả',5000,rich=True),'achieved_on':text('Ngày đạt',10),
                      'year':Rule('year','Năm đạt')}
EXPERIENCE_FIELDS = {**SOURCE_FIELDS,'project_name':text('Tên dự án',200,required=True),
                     'role':text('Vai trò',100),'duration':text('Thời gian tham gia',100),
                     'description':text('Mô tả',5000,rich=True)}
BATCH_FIELDS = {'name':text('Tên đợt NCKH',100,required=True), 'academic_year':text('Năm học',9,required=True),
                'description':text('Mô tả',5000,rich=True), 'start_date':text('Ngày bắt đầu',30,required=True),
                'end_date':text('Ngày kết thúc',30,required=True),'submission_deadline':text('Hạn nộp',30),
                'status':enum('Trạng thái đợt',('active','completed','hidden'))}
TOPIC_FIELDS = {'title':text('Tên đề tài',200,required=True),'name':text('Tên đề tài',200),
                'description':text('Mô tả đề tài',5000,rich=True),'raw_description':text('Mô tả đề tài',5000,rich=True),
                'batch_id':identifier('Đợt NCKH'), 'mentor_id':identifier('Giảng viên hướng dẫn'),
                'group_id':identifier('Nhóm',optional=True,zero=True),
                'members':collection('Thành viên nhóm',identifier('Thành viên'),5,unique=True),
                'domain':text('Lĩnh vực',100),'field':text('Lĩnh vực',100), 'major':text('Chuyên ngành',100),
                'faculty':text('Khoa',100),'status':enum('Trạng thái đề tài',('pending','waiting_for_members','faculty_pending','approved','rejected'))}
ACCOUNT_FIELDS = {**PROFILE_FIELDS,'username':text('Tên đăng nhập',50,required=True),
                  'password':text('Mật khẩu',256,required=True),'role':enum('Vai trò',('student','lecturer')),
                  'student_id':text('Mã sinh viên',20)}
COUNCIL_FIELDS = {'name':text('Tên hội đồng',255,required=True),'batch_id':identifier('Đợt NCKH'),
                  'meeting_date':text('Ngày họp',10,required=True),'meeting_time':text('Giờ họp',8,required=True),
                  'location':text('Địa điểm',255),'decision_number':text('Số quyết định',100),
                  'president':collection('Chủ tịch',identifier('Giảng viên'),1),
                  'secretary':collection('Thư ký',identifier('Giảng viên'),1),
                  'members':collection('Ủy viên',identifier('Giảng viên'))}
COUNCIL_FIELDS['topics'] = collection('Đề tài hội đồng',Rule('council_topic','Đề tài',nullable=False),minimum=1)
COUNCIL_FIELDS['block_supervisor'] = boolean('Chặn giảng viên hướng dẫn',allow_text=True)
CHAT_FIELDS = {'content':text('Tin nhắn',10000),'file_name':text('Tên tệp',255),
               'file_url':text('Đường dẫn tệp',255),
               'message_type':enum('Loại tin nhắn',('text','image','video','file','sticker'))}

SCHEMAS = {
    'auth.api_login': {'username':text('Tên đăng nhập',50,required=True),'password':text('Mật khẩu',256,required=True)},
    'auth_api.register': {**ACCOUNT_FIELDS,'role':text('Vai trò',20)}, 'accounts.create': ACCOUNT_FIELDS,
    'profile_api.update_profile':PROFILE_FIELDS,
    'profile_api.add_skill':{**SOURCE_FIELDS,'name':text('Tên kỹ năng',100,required=True)},
    'profile_api.edit_skill':{**SOURCE_FIELDS,'name':text('Tên kỹ năng',100,required=True)},
    'profile_api.add_achievement':ACHIEVEMENT_FIELDS,'profile_api.edit_achievement':ACHIEVEMENT_FIELDS,
    'profile_api.add_experience':EXPERIENCE_FIELDS,'profile_api.edit_experience':EXPERIENCE_FIELDS,
    'profile_evidence.upload_evidence':SOURCE_FIELDS,
    'batches.create_batch':BATCH_FIELDS,'batches.update_batch':BATCH_FIELDS,
    'groups.create_group':{'name':text('Tên nhóm',100,required=True),'batch_id':identifier('Đợt NCKH'),'leader_id':identifier('Trưởng nhóm')},
    'groups.add_member':{'student_id':identifier('Thành viên')},
    'group_registration.create_group':{'name':text('Tên nhóm',100)},
    'group_registration.update_group_name':{'name':text('Tên nhóm',100,required=True)},
    'group_registration.select_mentor':{'mentor_id':identifier('Giảng viên')},
    'topics.register_topic':TOPIC_FIELDS,'topics.update_topic':TOPIC_FIELDS,
    'topics.update_topic_title':TOPIC_FIELDS,'topics.change_mentor':{'mentor_id':identifier('Giảng viên')},
    'progress_api.add_milestone':{'name':text('Tên mốc',100,required=True),'description':text('Mô tả',5000,rich=True),'required':boolean('Báo cáo bắt buộc')},
    'progress_api.update_progress':{'milestone_id':identifier('Mốc báo cáo'),'percentage':integer('Tiến độ',0,100),'notes':text('Ghi chú',5000,rich=True)},
    'progress_rounds.rounds':{'name':text('Tên đợt báo cáo',100,required=True),'batch_id':identifier('Đợt NCKH'),
        'description':text('Mô tả',5000,rich=True),'required':boolean('Báo cáo bắt buộc'),'topic_ids':collection('Đề tài',identifier('Đề tài'),minimum=1,unique=True)},
    'calendar_api.create_event':{'title':text('Tiêu đề lịch hẹn',200,required=True),'topic_id':identifier('Đề tài',optional=True),
        'description':text('Nội dung lịch hẹn',5000,rich=True)},
    'calendar_api.update_event_status':{'status':enum('Trạng thái lịch hẹn',('pending','approved','rejected','cancelled')),
        'reason':text('Lý do / phản hồi',5000,rich=True)},
    'slots_api.create_slots':{'dates':collection('Ngày tạo lịch',text('Ngày',10,required=True),200),
        'slot_minutes':integer('Số phút mỗi khung giờ',10,120),'location':text('Địa điểm',255),'note':text('Ghi chú',255)},
    'slots_api.book_slot':{'group_id':identifier('Nhóm',optional=True)},
    'evaluation_api.create_council':COUNCIL_FIELDS,'evaluation_api.update_council':COUNCIL_FIELDS,
    'evaluation_api.manage_rubrics':{'name':text('Tên rubric',100,required=True),'id':identifier('Rubric',optional=True)},
    'evaluation_api.grade_topic':{'rubric_id':identifier('Rubric'),'comments':text('Nhận xét',5000,rich=True),
        'criteria_scores':Rule('object','Điểm tiêu chí')},
    'evaluation_api.auto_group_topics':{'batch_id':identifier('Đợt NCKH'),'max_topics_per_council':integer('Số nhóm mỗi hội đồng',2,10),
        'apply':boolean('Thành lập hội đồng'),'location':text('Địa điểm',255)},
    'assignment_api.reassign':{'topic_id':identifier('Đề tài'),'new_mentor_id':identifier('Giảng viên'),
        'reason':text('Lý do điều chuyển',300),'confirm_approved':boolean('Xác nhận điều chuyển')},
    'chat_api.send_message':CHAT_FIELDS,'chat_api.send_private_message':CHAT_FIELDS,
    'chat_api.send_community_message':CHAT_FIELDS,
    'student_api.lookup_student':{'student_id':text('Mã sinh viên',50,required=True),'code':text('Mã sinh viên',50,required=True)},
    'student_api.student_profile':{'bio':PROFILE_FIELDS['bio'],'phone':PROFILE_FIELDS['phone']},
}

REVIEW_FIELDS = {'reason':text('Kết quả xác minh',5000,required=True,rich=True),
                 'reference':text('Căn cứ đối chiếu',1000,required=True),
                 'rule_reference':text('Quy chế áp dụng',1000),'scoring_eligible':boolean('Điều kiện xét điểm')}
COLUMNS = collection('Cột dữ liệu',text('Tên cột',None,required=True),minimum=1,unique=True)
DATASET_FIELDS = {'dataset_id':text('Mã bộ dữ liệu',255,required=True)}
for endpoint in ('api_reliability','api_correlation','api_chi2','api_anova','api_descriptive'):
    SCHEMAS['analysis_bp.'+endpoint] = {**DATASET_FIELDS,'cols':COLUMNS}
SCHEMAS.update({
    'analysis_bp.api_regression':{**DATASET_FIELDS,'target':text('Biến phụ thuộc',None,required=True),'predictors':COLUMNS},
    'process.api_clean':{**DATASET_FIELDS,'drop_na':boolean('Xóa giá trị thiếu'),'drop_duplicates':boolean('Xóa dòng trùng')},
    'plot.api_plot':{**DATASET_FIELDS,'plots':collection('Biểu đồ',Rule('plot','Biểu đồ',nullable=False),minimum=1)},
    'powerbi.api_generate_pbi_info':DATASET_FIELDS,
    'powerbi.api_powerbi_data':DATASET_FIELDS,
    'assistant.api_assistant':{**DATASET_FIELDS,'prompt':text('Câu hỏi',10000,required=True),'cols':COLUMNS,
        'selected_col':text('Cột dữ liệu',None),'model':text('Mô hình',100)},
    'ai_ideas.chat_ideas':{'message':text('Câu hỏi',6000,required=True),
        'history':collection('Lịch sử hội thoại',Rule('history_item','Lượt hội thoại',nullable=False),30)},
    'document.generate_doc':{'col_name':text('Tên các cột',None),'dataset_id':DATASET_FIELDS['dataset_id'],
        'analysis_ii':text('Phân tích',None),'analysis_meth':text('Phương pháp',None),
        'analysis_iv':text('Kết quả',None),'analysis_v':text('Kết luận',None),
        'total_rows':integer('Số dòng',0,2_147_483_647),'total_cols':integer('Số cột',0,2_147_483_647),
        'image':text('Ảnh biểu đồ',None),'stats_type':text('Loại thống kê',50),'stats_data':Rule('object','Dữ liệu thống kê')},
    'topics.handle_invitation':{'group_id':identifier('Nhóm'),'msg_id':identifier('Lời mời',optional=True),
        'action':enum('Phản hồi lời mời',('accepted','rejected')),'reason':text('Lý do từ chối',5000)},
    'topics.approve_topic':{'status':enum('Kết quả',('faculty_pending','approved','rejected')),
        'reason':text('Lý do',5000,rich=True),'note':text('Nhận xét',5000,rich=True)},
    'topics.faculty_approve_topic':{'new_mentor_id':identifier('Giảng viên',optional=True),
        'change_reason':text('Lý do điều chuyển',5000,rich=True)},
    'topics.faculty_reject_topic':{'note':text('Lý do từ chối',5000,required=True,rich=True)},
    'group_registration.invite_member':{'student_id':Rule('student_reference','Mã sinh viên',nullable=False),
        'student_code':text('Mã sinh viên',50,required=True)},
    'group_registration.invite_member_direct':{'student_id':Rule('student_reference','Mã sinh viên',nullable=False),
        'student_code':text('Mã sinh viên',50,required=True)},
    'profile_evidence.review_evidence':REVIEW_FIELDS,'profile_evidence.reject_fraud':REVIEW_FIELDS,
    'submissions_api.upload_file':{'topic_id':identifier('Đề tài'),'milestone_id':identifier('Mốc báo cáo',optional=True),
        'round_id':identifier('Đợt nộp',optional=True),
        'notes':text('Ghi chú',5000,rich=True),'external_link':text('Link bổ trợ',500),
        'type':enum('Loại báo cáo',('outline','progress','final','summary','slide','other'))},
    'submissions_api.review_submission':{'feedback':text('Nhận xét',5000,rich=True),
        'status':enum('Trạng thái',('approved','submitted','revision_required'))},
    'submissions_api.add_feedback':{'feedback':text('Nhận xét',5000,required=True,rich=True),
        'status':enum('Trạng thái',('approved','submitted','revision_required'))},
    'submissions_api.faculty_review_submission':{'faculty_feedback':text('Nhận xét của Khoa',5000,rich=True),
        'faculty_status':enum('Trạng thái của Khoa',('approved','revision_required')),'approve_topic':boolean('Phê duyệt đề tài')},
    'documents_api.upload_template':{'name':text('Tên tài liệu',100,required=True),'type':text('Loại tài liệu',50)},
})
SCHEMAS['evaluation_api.manage_rubrics']['criteria_json'] = Rule('rubric_criteria','Tiêu chí rubric',nullable=False)
SCHEMAS['calendar_bp.create_meeting'] = {**SCHEMAS['calendar_api.create_event'],
    'start_time':text('Giờ bắt đầu',30),'end_time':text('Giờ kết thúc',30),
    'date_time':text('Thời gian lịch hẹn',30)}
SCHEMAS['chat_bp.create_message'] = {'text':text('Tin nhắn',10000,required=True),'receiver_id':identifier('Người nhận')}
SCHEMAS['profile_evidence.upload_evidence'].update({
    'kind':enum('Loại minh chứng',('transcript','skill','achievement','experience')),
    'item_id':identifier('Mục hồ sơ',optional=True)})
SCHEMAS['evaluation_api.update_topic_result'] = {'defense_status':enum('Kết quả nghiệm thu',('pending','passed','failed'))}
SCHEMAS['topics.update_topic']['reason'] = text('Lý do thay đổi',5000,rich=True)

REQUIRED_FIELDS = {
    'auth.api_login':('username','password'), 'auth_api.register':('username','password','full_name','email'),
    'accounts.create':('username','password','full_name','email'),
    'profile_api.add_skill':('name',),'profile_api.add_achievement':('name',),
    'profile_api.add_experience':('project_name',),
    'batches.create_batch':('name','start_date','end_date'),
    'groups.create_group':('name','batch_id','leader_id'), 'groups.add_member':('student_id',),
    'group_registration.update_group_name':('name',),'group_registration.select_mentor':('mentor_id',),
    'topics.register_topic':('mentor_id',),'topics.update_topic_title':('title',),
    'topics.approve_topic':('status',),'topics.faculty_reject_topic':('note',),
    'topics.handle_invitation':('group_id','action'),
    'progress_api.add_milestone':('name','deadline'),'progress_api.update_progress':('milestone_id','percentage'),
    'progress_rounds.rounds':('name','batch_id','deadline'),
    'calendar_api.create_event':('title','start_time'),'calendar_api.update_event_status':('status',),
    'slots_api.create_slots':('start_time','end_time'),
    'evaluation_api.create_council':('name','batch_id','meeting_date','meeting_time','topics','president','secretary','members'),
    'evaluation_api.manage_rubrics':('name','criteria_json','total_score'),
    'assignment_api.reassign':('topic_id','new_mentor_id'),
    'submissions_api.add_feedback':('feedback',),
    'profile_evidence.review_evidence':('decision','method','reference','reason'),
    'profile_evidence.reject_fraud':('reference','reason'),
    'chat_bp.create_message':('text','receiver_id'),
    'ai_ideas.chat_ideas':('message',),
    'analysis_bp.api_reliability':('dataset_id','cols'), 'analysis_bp.api_correlation':('dataset_id','cols'),
    'analysis_bp.api_descriptive':('dataset_id','cols'), 'analysis_bp.api_anova':('dataset_id','cols'),
    'analysis_bp.api_chi2':('dataset_id','cols'),'analysis_bp.api_regression':('dataset_id','target','predictors'),
    'process.api_clean':('dataset_id',),'plot.api_plot':('dataset_id','plots'),
    'assistant.api_assistant':('prompt',),'powerbi.api_generate_pbi_info':('dataset_id',),
}

ROUND_CONFIG_FIELDS = {
    'name': text('Tên đợt nộp',150,required=True), 'batch_id': identifier('Đợt NCKH'),
    'faculty': text('Đơn vị áp dụng',100), 'contact': text('Đầu mối hỗ trợ',300),
    'opens_at': text('Thời điểm mở nhận',40,required=True), 'deadline': text('Hạn nộp',40,required=True),
    'review_deadline': text('Hạn xét duyệt',40),
    'description': text('Mô tả',10000,rich=True), 'content_requirements': text('Yêu cầu báo cáo',10000,rich=True),
    'reason': Rule('text','Lý do thay đổi',maximum=1000,nullable=False),
    'required': boolean('Bắt buộc'), 'allow_late': boolean('Nộp muộn'), 'allow_resubmission': boolean('Nộp lại'),
    'reminder_days': collection('Ngày nhắc hạn',integer('Ngày nhắc hạn',1,30),maximum=30),
    'topic_ids': collection('Đề tài',identifier('Đề tài'),minimum=1,unique=True),
}
for endpoint in ('rounds','detail','save_and_issue'):
    SCHEMAS['submission_rounds.'+endpoint] = ROUND_CONFIG_FIELDS
for endpoint in ('state','add_targets','extension','retire_document','upload_document','delete_round'):
    SCHEMAS['submission_rounds.'+endpoint] = {'reason': text('Lý do',1000,required=True)}
SCHEMAS['submission_rounds.state']['status'] = enum('Trạng thái',('archived','cancelled'))
SCHEMAS['submission_rounds.add_targets']['topic_ids'] = ROUND_CONFIG_FIELDS['topic_ids']
SCHEMAS['submission_rounds.extension']['deadline'] = text('Hạn gia hạn',40,required=True)
SCHEMAS['submission_rounds.publish'] = {'publication_at':text('Thời điểm công bố',40)}


def validate_request():
    from flask import request
    if request.method not in ('POST','PUT','PATCH','DELETE'):
        return
    data = request.get_json(silent=True) if request.is_json else request.form
    if data is None:
        return
    validate_json_values(data)
    for name in REQUIRED_FIELDS.get(request.endpoint,()):
        if name not in data:
            rule = SCHEMAS.get(request.endpoint,{}).get(name)
            label = rule.label if rule else name
            raise ValueError(f'Cần nhập {label}.')
    for name, rule in SCHEMAS.get(request.endpoint,{}).items():
        if name in data:
            validate_field(data[name],rule)
            if request.is_json and data[name] is None and rule.kind == 'text' and rule.nullable:
                data[name] = ''
    if request.endpoint == 'document.generate_doc':
        validate_document(data)
