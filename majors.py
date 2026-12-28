"""Training majors belong to the IT curriculum, independently of research directions."""
from faculty_scope import _key

IT_MAJORS=(
    'Công nghệ thông tin',
    'Công nghệ phần mềm',
    'Mạng và an toàn hệ thống',
    'Công nghệ đa phương tiện',
)
ALIASES={
    'cntt':IT_MAJORS[0],'it':IT_MAJORS[0],'information technology':IT_MAJORS[0],
    'cnpm':IT_MAJORS[1],'se':IT_MAJORS[1],'software engineering':IT_MAJORS[1],'ky thuat phan mem':IT_MAJORS[1],
    'mang may tinh va an toan thong tin':IT_MAJORS[2],'mang an toan thong tin':IT_MAJORS[2],
    'mang va an toan thong tin':IT_MAJORS[2],'mang va an toan he thong':IT_MAJORS[2],
    'cong nghe da phuong tien':IT_MAJORS[3],'da phuong tien':IT_MAJORS[3],'multimedia':IT_MAJORS[3],
}
ALIASES.update({_key(value):value for value in IT_MAJORS})


def canonical_major(value):
    original=str(value or '').strip();key=_key(original)
    for prefix in ('cu nhan ','ky su ','nganh ','chuyen nganh '):
        if key.startswith(prefix):key=key[len(prefix):]
    return ALIASES.get(key,original)


def major_options(existing=()):
    # Keep unrecognized historical values available without inventing anyone's major.
    extras=sorted({canonical_major(value) for value in existing if value and str(value).strip() and canonical_major(value) not in IT_MAJORS})
    return [*IT_MAJORS,*extras]
