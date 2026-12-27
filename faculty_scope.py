"""The portal belongs to CNTT; departments are separate profile settings."""
import re
import unicodedata

FACULTY_NAME = 'Khoa Công nghệ thông tin'
DEPARTMENTS = (
    'Công nghệ phần mềm',
    'Khoa học máy tính',
    'Hệ thống thông tin',
    'Mạng & An toàn thông tin',
)


def _key(value):
    text = unicodedata.normalize('NFD', str(value or '').lower().replace('đ', 'd'))
    text = ''.join(char for char in text if unicodedata.category(char) != 'Mn')
    return re.sub(r'[^a-z0-9]+', ' ', text).strip()


def is_cntt(value):
    return _key(value) in ('cntt', 'khoa cntt', 'cong nghe thong tin', 'khoa cong nghe thong tin')


def normalize_department(value):
    key = _key(value)
    if key.startswith('bo mon '):
        key = key[7:]
    for department in DEPARTMENTS:
        if key == _key(department):
            return department
    if key in ('mang may tinh', 'mang may tinh an toan thong tin', 'mang attt'):
        return DEPARTMENTS[-1]
    raise ValueError('Chọn bộ môn thuộc CNTT trong danh sách.')


def account_unit(value=None, department=None):
    """Accept legacy forms that used faculty to submit an IT department."""
    legacy_department = None
    if value and not is_cntt(value):
        legacy_department = normalize_department(value)
    return FACULTY_NAME, normalize_department(department) if department else legacy_department
