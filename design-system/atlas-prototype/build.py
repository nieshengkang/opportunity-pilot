"""Produce a self-contained demo with no requested network resources."""
from pathlib import Path
import base64,re,json
p=Path(__file__).resolve().parent
text=(p/'index.html').read_text(encoding='utf8')
def style(m):
    return '<style>'+ (p/m[1]).read_text(encoding='utf8')+'</style>'
def script(m):
    js=(p/m[1]).read_text(encoding='utf8')
    if m[1]=='atlas.js':
        imgs={f.stem:'data:image/png;base64,'+base64.b64encode(f.read_bytes()).decode() for f in (p/'ip').glob('*.png') if f.stem not in ['proof','poses']}
        js='const embeddedIP='+json.dumps(imgs)+';\n'+js.replace('ip/${n}.png','${embeddedIP[n]}')
    return '<script>'+js+'</script>'
text=re.sub(r'<link rel="stylesheet" href="([^"]+\.css)">',style,text)
text=re.sub(r'<script src="([^"]+)"></script>',script,text)
assert '<script src=' not in text and 'ip/${n}' not in text
(p/'商机智航-交互原型.html').write_text(text,encoding='utf8')

