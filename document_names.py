"""Readable attachment labels; storage identifiers never become download names."""
from pathlib import PurePosixPath
import re

TECHNICAL_PREFIX = re.compile(r'^(?:(?:[0-9a-f]{32}|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})[_\s-]+)+', re.I)
PURPOSE = {'template':'Mẫu báo cáo', 'guideline':'Hướng dẫn nộp báo cáo', 'reference':'Tài liệu tham khảo'}
REPORT = {'outline':'đề cương chi tiết', 'progress':'báo cáo tiến độ', 'final':'báo cáo tổng kết', 'slide':'slide và phụ lục'}


def readable_filename(value, fallback='Tài liệu', limit=86):
    filename = PurePosixPath(str(value or '').replace('\\', '/')).name
    filename = ''.join(char for char in filename if ord(char) >= 32).strip(' .')
    cleaned = TECHNICAL_PREFIX.sub('', filename)
    suffix = PurePosixPath(cleaned).suffix.lower()
    if not re.fullmatch(r'\.[a-z0-9]{1,8}', suffix):
        suffix = ''
    if not cleaned or cleaned != filename or len(cleaned) > limit:
        return fallback[:limit-len(suffix)].rstrip(' .') + suffix
    return cleaned


def document_filename(doc):
    report_type = REPORT.get(doc.round.report_type, 'báo cáo')
    title = {'template':f'Mẫu {report_type}', 'guideline':f'Hướng dẫn nộp {report_type}',
             'reference':f'Tài liệu tham khảo {report_type}'}.get(doc.kind, 'Tài liệu báo cáo')
    peers = sorted((item for item in doc.round.documents if item.kind == doc.kind), key=lambda item:item.id or 0)
    if len(peers) > 1 and doc in peers:
        title += f' ({peers.index(doc)+1})'
    return readable_filename(doc.original_name, title)


def attachment_label(value):
    value = str(value or '')
    prefix, separator, filename = value.partition(': ')
    kinds = {'Biểu mẫu':'Mẫu báo cáo', 'Mẫu báo cáo':'Mẫu báo cáo', 'Văn bản triển khai':'Hướng dẫn nộp báo cáo',
             'Tài liệu tham khảo':'Tài liệu tham khảo'}
    if separator and prefix in kinds:
        return prefix + ': ' + readable_filename(filename, kinds[prefix])
    return readable_filename(value)
