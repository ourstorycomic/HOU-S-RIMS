"""Shared research taxonomy for proposals, lecturer filters and mentor ranking."""
from faculty_scope import _key

RESEARCH_FIELDS={
    'Công nghệ phần mềm': ('software','software engineering','công nghệ phần mềm','web','mobile','kiểm thử','saas','devops','react','front-end'),
    'Hệ thống thông tin': ('hệ thống thông tin','database','cơ sở dữ liệu','gis','mis','quản lý đào tạo','chuyển đổi số','giáo dục số'),
    'Mạng máy tính & An toàn thông tin': ('security','an toàn thông tin','mạng máy tính','network','bảo mật','mật mã','giấu tin','an ninh mạng'),
    'Trí tuệ nhân tạo & Khoa học dữ liệu': ('ai','data','nlp','vision','học sâu','học máy','trí tuệ nhân tạo','thị giác máy tính','deep learning','machine learning','khoa học dữ liệu','xử lý ảnh'),
    'Xử lý ngôn ngữ tự nhiên & LLMs': ('nlp','xử lý ngôn ngữ tự nhiên','ngôn ngữ tự nhiên','llm','llms','mô hình ngôn ngữ','natural language'),
    'Hệ thống nhúng & IoT': ('hệ thống nhúng','iot','internet vạn vật','internet of things','embedded','vi điều khiển','raspberry'),
    'Khoa học máy tính': ('khoa học máy tính','computer science','thuật toán','tối ưu'),
    'Đồ họa đa phương tiện': ('đa phương tiện','multimedia','đồ họa','ui/ux','game','3d','thực tế ảo','ar/vr'),
}
LEGACY_DIRECTIONS={
    'ai_vision':'Trí tuệ nhân tạo & Khoa học dữ liệu','AI':'Trí tuệ nhân tạo & Khoa học dữ liệu',
    'Trí tuệ nhân tạo & Thị giác máy tính':'Trí tuệ nhân tạo & Khoa học dữ liệu',
    'security':'Mạng máy tính & An toàn thông tin','An toàn thông tin & Mật mã học':'Mạng máy tính & An toàn thông tin',
    'nlp_llm':'Xử lý ngôn ngữ tự nhiên & LLMs','se_web':'Công nghệ phần mềm','Công nghệ phần mềm & Web/App':'Công nghệ phần mềm',
    'iot_embedded':'Hệ thống nhúng & IoT','is_edtech':'Hệ thống thông tin','Hệ thống thông tin & Chuyển đổi số':'Hệ thống thông tin',
}
_NORMALIZED={_key(value):value for value in RESEARCH_FIELDS}
_NORMALIZED.update({_key(alias):value for alias,value in LEGACY_DIRECTIONS.items()})


def canonical_research_field(value):
    return _NORMALIZED.get(_key(value),str(value or '').strip())
