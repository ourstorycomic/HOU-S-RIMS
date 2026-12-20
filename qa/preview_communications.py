"""Generate local previews from the same fixtures and renderer used in delivery tests."""
from pathlib import Path
from html import escape
from check_communications import SAMPLES
from communications import presentation,email_document
ROOT=Path(__file__).resolve().parents[1]
folder=ROOT/'qa/email-previews';folder.mkdir(exist_ok=True)
links=[]
for index,(kind,content) in enumerate(SAMPLES,1):
    view=presentation(content);filename=f'{index:02d}-{kind}.html'
    (folder/filename).write_text(email_document('[HOU S-RIMS] '+view['title'],'',content),encoding='utf-8')
    links.append(f'<li><a href="{filename}">{escape(view["title"])}</a><span>{escape(view["category"])}</span></li>')
(folder/'index.html').write_text('''<!doctype html><html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Mẫu email HOU S-RIMS</title><style>body{font:15px/1.6 Arial,sans-serif;background:#f8fafc;color:#334155;margin:0;padding:32px 20px}main{max-width:760px;margin:auto}h1{font-size:26px;color:#0f172a}p{color:#64748b}ul{list-style:none;margin:28px 0;padding:0;background:white;border:1px solid #e2e8f0;border-radius:10px;overflow:hidden}li{padding:16px 20px;border-bottom:1px solid #e2e8f0}a{color:#1d4ed8;text-decoration:none;font-weight:600}span{display:block;color:#64748b;font-size:12px;margin-top:4px}</style></head><body><main><h1>Mẫu email HOU S-RIMS</h1><p>Chọn từng mẫu để xem bố cục email. Nội dung minh họa, không phải email đã gửi.</p><ul>'''+''.join(links)+'</ul></main></body></html>',encoding='utf-8')
print(f'Generated {len(links)} email previews: qa/email-previews/index.html')
