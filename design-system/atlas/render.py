"""Render the individual fixed artboards, validate text boundaries and role-specific omissions."""
import json,sys,hashlib
from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image,ImageChops
d=Path(__file__).resolve().parent
rows=json.loads((d/'catalog.js').read_text(encoding='utf-8').split('=',1)[1].strip().rstrip(';'))
ev=d.parents[1]/'planning/progress/2027-01-02/atlas-suite'
ev.mkdir(exist_ok=True,parents=True)
reports=[]
with sync_playwright() as pw:
    b=pw.chromium.launch(channel='chrome',args=['--disable-lcd-text','--font-render-hinting=none'])
    page=b.new_page(viewport={'width':1600,'height':1000},device_scale_factor=2)
    errors=[]
    page.on('pageerror',lambda error:errors.append(str(error)))
    page.goto((d/'board.html').as_uri()+'#D04')
    page.evaluate('async()=>{await document.fonts.ready;await Promise.all(Array.from(document.images,img=>img.decode()))}')
    import io
    ref=Image.open(io.BytesIO(page.screenshot(scale='css'))).convert('RGB')
    assert not ImageChops.difference(ref,Image.open(d/'D04.png').convert('RGB')).getbbox(), 'D04 drift'
    for x in rows:
        k=x['id']
        if len(sys.argv)>1 and k not in sys.argv[1:] and x['page'] not in sys.argv[1:]:continue
        errors.clear()
        if k=='D04':
            path=d/'screens/D04.png'
            assert path.read_bytes()==(d/'D04.png').read_bytes()
            reports.append(dict(id=k,source='approved',issues=[],hash=hashlib.sha256(path.read_bytes()).hexdigest()))
            continue
        try:
            page.evaluate('(key)=>draw(key)',k)
            page.evaluate('async()=>{await document.fonts.ready;await Promise.all(Array.from(document.images,img=>img.decode()))}')
            result=page.evaluate("""()=>{let issues=[];
            for(let el of document.querySelectorAll('body,main,section,aside,.box,.pair,.stack,.steps,.control,td,th,.nums,.metric,.dialog,.welcome,.sheet,.paper,.node,.trace-row,.horizontal,.miniArt,.badge,.slab,.sheet .row,.footer,.action,button,.idrow,h1,h2,h3,.title,.trace,.col,.hero')){
              let z=el.getBoundingClientRect(),dx=el.scrollWidth-el.clientWidth,dy=el.scrollHeight-el.clientHeight;
              if(dx>2||dy>2||z.bottom>1001||z.right>1601||z.left<0||z.top<0)issues.push([el.className||el.tagName,el.textContent.trim().slice(0,16),dx,dy,Math.round(z.bottom)])
            }
            return {issues,text:document.body.innerText}}""")
            txt=result['text']
            if 'undefined' in txt or 'NaN' in txt or 'null' in txt:errors.append('invalid text')
            if x['user']=='T' and any(t in txt for t in ['¥','353,464','360,000','税额','折扣','预算','345,780','含税']):errors.append('check tech scope')
            if x['user']=='F' and any(t in txt for t in ['每台接入','D1@2','D2@1','园区 A','客户原话','单台容量']):errors.append('check finance scope')
            if (x['user'] in ['O','N','P','K'] or k in ['revoked','deniedFile']) and any(t in txt for t in ['三园区门禁项目','OP-001','ACME','353,464','360,000']):errors.append('check restricted scope')
            path=d/'screens'/(k+'.png')
            page.screenshot(path=str(path),scale='css',animations='disabled')
            assert Image.open(path).size==(1600,1000)
            issues=result['issues']+errors
            if issues:print(k,issues[:7],flush=True)
            reports.append(dict(id=k,issues=issues,hash=hashlib.sha256(path.read_bytes()).hexdigest()))
        except Exception as exc:
            print(k,str(exc)[:400],flush=True)
    b.close()
print('rendered',len(reports),'issues',len([r for r in reports if r['issues']]))
if len(sys.argv)==1:
    report=dict(browser=b.version,scope='1600 x 1000 / DPR 2 / CSS PNG',results=reports)
    (ev/'audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=1),encoding='utf8')
    assert len(rows)==len(reports) and not any(i['issues'] for i in reports)

