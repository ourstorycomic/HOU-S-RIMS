"""IT training programs preserve the qualification separately from research directions."""
from faculty_scope import _key

TRAINING_MAJORS=(
    'Công nghệ thông tin',
    'Công nghệ phần mềm',
    'Mạng và an toàn hệ thống',
    'Công nghệ đa phương tiện',
)
IT_MAJORS=(
    'Cử nhân Công nghệ thông tin',
    'Cử nhân Công nghệ phần mềm',
    'Kỹ sư Công nghệ phần mềm',
    'Cử nhân Mạng và an toàn hệ thống',
    'Kỹ sư Mạng và an toàn hệ thống',
    'Cử nhân Công nghệ đa phương tiện',
)
ALIASES={
    'cntt':TRAINING_MAJORS[0],'it':TRAINING_MAJORS[0],'information technology':TRAINING_MAJORS[0],
    'cnpm':TRAINING_MAJORS[1],'se':TRAINING_MAJORS[1],'software engineering':TRAINING_MAJORS[1],'ky thuat phan mem':TRAINING_MAJORS[1],
    'mang may tinh va an toan thong tin':TRAINING_MAJORS[2],'mang an toan thong tin':TRAINING_MAJORS[2],
    'mang va an toan thong tin':TRAINING_MAJORS[2],'mang va an toan he thong':TRAINING_MAJORS[2],
    'cong nghe da phuong tien':TRAINING_MAJORS[3],'da phuong tien':TRAINING_MAJORS[3],'multimedia':TRAINING_MAJORS[3],
}
ALIASES.update({_key(value):value for value in TRAINING_MAJORS})


def canonical_major(value):
    original=str(value or '').strip();key=_key(original)
    for prefix in ('chuyen nganh ','nganh '):
        if key.startswith(prefix):key=key[len(prefix):]
    qualification=''
    for prefix,label in (('cu nhan ','Cử nhân'),('ky su ','Kỹ sư')):
        if key.startswith(prefix):qualification=label;key=key[len(prefix):];break
    major=ALIASES.get(key)
    if not major:return original
    if qualification:
        program=qualification+' '+major
        return program if program in IT_MAJORS else original
    # These two majors have a single program. The other two require the user
    # to specify their actual qualification; never guess from an old bare name.
    if major in (TRAINING_MAJORS[0],TRAINING_MAJORS[3]):return 'Cử nhân '+major
    return major


def major_label(value):
    program=canonical_major(value)
    if program in (TRAINING_MAJORS[1],TRAINING_MAJORS[2]):
        return program+' (chưa cập nhật hệ đào tạo)'
    return program


def major_options(existing=()):
    extras=sorted({canonical_major(value) for value in existing if value and str(value).strip() and canonical_major(value) not in IT_MAJORS})
    return [*IT_MAJORS,*extras]
