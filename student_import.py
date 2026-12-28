"""Preview and validate internal student imports before creating any account."""
from majors import canonical_major
import csv
import io
import re
from pathlib import Path
from faculty_scope import FACULTY_NAME, _key

ALIASES={'mssv':'student_id','ma sinh vien':'student_id','student id':'student_id',
    'ho ten':'full_name','ho va ten':'full_name','full name':'full_name','email':'email',
    'chuyen nganh':'major','major':'major','lop':'class_name','class name':'class_name',
    'mat khau':'password','password':'password'}


def parse_students(upload):
    if not upload or not upload.filename:
        raise ValueError('Chọn tệp CSV hoặc XLSX.')
    raw=upload.read(3*1024*1024+1)
    if len(raw)>3*1024*1024:raise ValueError('Tệp nhập tối đa 3 MB.')
    suffix=Path(upload.filename).suffix.lower()
    if suffix=='.csv':
        try:
            content=raw.decode('utf-8-sig')
        except UnicodeDecodeError:raise ValueError('Lưu CSV với mã hóa UTF-8.') from None
        sample=content[:4096]
        delimiter=';' if sample.count(';')>sample.count(',') else ','
        rows=list(csv.reader(io.StringIO(content),delimiter=delimiter))
    elif suffix=='.xlsx':
        from openpyxl import load_workbook
        try:
            workbook=load_workbook(io.BytesIO(raw),read_only=True,data_only=True)
            rows=list(workbook.active.iter_rows(min_row=1,max_row=202,values_only=True));workbook.close()
        except Exception:raise ValueError('Không đọc được tệp XLSX.') from None
    else:raise ValueError('Chỉ nhận CSV hoặc XLSX.')
    rows=[row for row in rows if any(value is not None and str(value).strip() for value in row)]
    if len(rows)<2:raise ValueError('Tệp cần hàng tiêu đề và dữ liệu sinh viên.')
    if len(rows)>201:raise ValueError('Mỗi lần nhập tối đa 200 sinh viên.')
    headers=[ALIASES.get(_key(value)) for value in rows[0]]
    if not {'student_id','full_name','email'}.issubset(headers):raise ValueError('Thiếu cột MSSV, Họ tên hoặc Email.')
    if len([value for value in headers if value])!=len(set(value for value in headers if value)):
        raise ValueError('Tiêu đề cột bị trùng.')
    records=[];errors=[];ids=set();emails=set()
    for line,row in enumerate(rows[1:],2):
        record={key:str(value or '').strip() for key,value in zip(headers,row) if key}
        sid=record.get('student_id','');email=record.get('email','').lower();record['email']=email
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{2,49}',sid):errors.append(f'Dòng {line}: MSSV không hợp lệ.')
        if not record.get('full_name') or len(record['full_name'])>100:errors.append(f'Dòng {line}: Họ tên bắt buộc, tối đa 100 ký tự.')
        if len(email)>120 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email):errors.append(f'Dòng {line}: Email không hợp lệ.')
        if sid.casefold() in ids or email in emails:errors.append(f'Dòng {line}: MSSV hoặc email trùng trong tệp.')
        if record.get('password') and not 12<=len(record['password'])<=256:errors.append(f'Dòng {line}: Mật khẩu từ 12 đến 256 ký tự.')
        if len(record.get('major',''))>100 or len(record.get('class_name',''))>50:errors.append(f'Dòng {line}: Chuyên ngành hoặc lớp quá dài.')
        ids.add(sid.casefold());emails.add(email)
        record['major']=canonical_major(record.get('major'))
        record['faculty']=FACULTY_NAME;records.append(record)
    return records,errors
