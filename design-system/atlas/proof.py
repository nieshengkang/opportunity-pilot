"""Open every gallery destination, check the original set, and make visual indexes."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import json,hashlib,html
d=Path(__file__).resolve().parent
ev=d.parents[1]/'planning/progress/2027-01-02/atlas-suite'
rows=json.loads((d/'catalog.js').read_text(encoding='utf8').split('=',1)[1].strip().rstrip(';'))
old=(ev/'baseline.txt').read_text(encoding='utf-8-sig').splitlines()
for line in old:
    sha,path=line.split(' ',1)
    assert sha.lower()==hashlib.sha256((d.parents[1]/path).read_bytes()).hexdigest(),path
imgs={x['id']:hashlib.sha256((d/'screens'/(x['id']+'.png')).read_bytes()).hexdigest() for x in rows}
assert len(set(imgs.values()))==len(rows),'duplicate images'
print('originals intact',len(old),'unique screenshots',len(imgs),flush=True)
with sync_playwright() as pw:
    b=pw.chromium.launch(channel='chrome',args=['--disable-lcd-text','--font-render-hinting=none'])
    page=b.new_page(viewport={'width':1540,'height':1000})
    problems=[]
    page.on('pageerror',lambda error:problems.append(str(error)))
    url=(d/'index.html').as_uri()
    page.goto(url)
    def ready(k,n):
        page.wait_for_function("""([k,n])=>{const a=[...document.querySelectorAll('#stage img')];return a.length==n && a.every(i=>i.naturalWidth>0 && i.src.endsWith('/'+k+'.png'))}""",arg=[k,n],timeout=4500)
    ready('D08',1)
    page.screenshot(path=str(ev/'gallery.png'))
    page.select_option('#compare','abc')
    for x in rows:
        page.evaluate('(s)=>location.hash=s',x['id'])
        ready(x['id'],1+x['a']+x['b'])
    page.goto((d/'compare.html').as_uri())
    page.wait_for_url(url+'?compare=abc#D04')
    ready('D04',3)
    page.screenshot(path=str(ev/'three-versions.png'))
    page.locator('button[data-version=c]').click()
    ready('D04',1)
    page.select_option('#related','quotePreview')
    ready('quotePreview',1)
    if not page.is_visible('#search'):page.click('#toggle')
    page.fill('#search','回退校验失败')
    page.press('#search','Enter')
    ready('kbRollbackFailed',1)
    page.set_default_timeout(5000)
    page.set_viewport_size({'width':390,'height':844})
    page.goto(url+'#D26')
    ready('D26',1)
    assert page.evaluate('document.documentElement.scrollWidth<=390')
    assert not problems,problems
    page.close()
    page=b.new_page()
    page.goto((d/'wireframes.html').as_uri())
    page.on('pageerror',lambda error:problems.append(str(error)))
    print('gallery checked',flush=True)
    def overview(items,name,cols,size,head):
        page.set_viewport_size({'width':cols*(size+20)+44,'height':400})
        body='<style>*{box-sizing:border-box}body{margin:0;background:#eaf2ff;font:16px Microsoft YaHei;color:#12305d;padding:22px 32px}h1{font-size:26px}section{display:grid;grid-template-columns:repeat('+str(cols)+',1fr);gap:20px}img{display:block;width:100%;border-radius:7px}b{font-weight:500;display:block;padding:9px 0 0}span{color:#2569e7;margin-right:10px}article{min-width:0}</style>'
        page.set_content(body+'<h1>商机智航　/　'+head+'</h1><section>'+''.join('<article><img src="'+(d/'screens'/(i['id']+'.png')).as_uri()+'"><b><span>'+i['page']+'</span>'+html.escape(i['title'])+'</b></article>' for i in items)+'</section>')
        page.evaluate('async()=>await Promise.all(Array.from(document.images,i=>i.decode()))')
        page.screenshot(path=str(name),full_page=True,quality=91)
    overview(rows[:26],d/'overview.jpg',4,490,'Atlas　·　26 个主屏')
    for i in range(0,len(rows),24):
        overview(rows[i:i+24],ev/f'contact-{1+i//24}.jpg',4,343,'分屏核对　'+str(i+1)+'–'+str(min(i+24,len(rows))))
    b.close()
assert not problems,problems
print('all passed')
(ev/'gallery-check.json').write_text(json.dumps(dict(original_files=len(old),unique_PNGs=len(imgs),gallery_scenes=len(rows),versions_checked=sum(1+r['a']+r['b'] for r in rows),errors=problems),indent=2),encoding='utf8')

