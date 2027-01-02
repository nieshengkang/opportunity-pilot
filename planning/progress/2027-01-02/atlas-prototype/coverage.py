from playwright.sync_api import sync_playwright
from pathlib import Path
pw=sync_playwright().start()
b=pw.chromium.launch(channel='chrome')
page=b.new_page(offline=True,viewport=dict(width=1600,height=1048))
errs=[]
page.on("pageerror",lambda e:errs.append(str(e)+' '+str(e.stack)[:300]))
page.set_default_timeout(2400)
page.goto(Path('design-system/atlas-prototype/商机智航-交互原型.html').resolve().as_uri())
ev=Path('planning/progress/2027-01-02/atlas-prototype')

import json
results=page.evaluate("""()=>{
const problems=[],rendered=[],log=[]
for(const x of catalog){
 try{
 seed(x.id)
 let overflow=Array.from(document.querySelectorAll('.paper,.box,.sheet,.pair,.dialog,.footer,.hero,.nums')).filter(el=>el.getBoundingClientRect().bottom>innerHeight+3||el.scrollHeight>el.clientHeight+5||el.scrollWidth>el.clientWidth+10).map(el=>el.className)
 if(overflow.length)problems.push([x.id,overflow])
 if(id!==x.id||!document.querySelector('#workspace h1')||/undefined|NaN/.test(document.body.innerText))problems.push([x.id,id,'render'])
 rendered.push(id)
 const controls=()=>[...document.querySelectorAll(document.querySelector('.scrim')?'.scrim button:not(:disabled)':'#workspace button:not(:disabled),#workspace .a-link,#workspace .tablist span,#workspace .link')].filter(e=>!e.hidden&&e.offsetHeight&&e.textContent)
 const count=controls().length
 for(let i=0;i<count;i++){
 seed(x.id)
 let el=controls()[i];if(!el)continue
 const label=el.innerText
 if(/下载/.test(label))continue
 el.click()
 log.push([x.id,label,id])
 if($('#tip').classList.contains('show')&&$('#tip').innerText.includes('流程导航'))problems.push([x.id,label])
 }
 }catch(e){problems.push([x.id,e.message])}
}
return {rendered,problems,log}
}""")
for w,h in [(1366,768),(1920,1080),(1280,800)]:
 page.set_viewport_size(dict(width=w,height=h))
 page.evaluate("()=>{resizeStage();seed('D08')}")
 page.locator('[data-tool=lab]').click()
 page.locator('#labQuery').fill('generationFailed')
 page.locator('#picker .option').first.click()
 assert page.evaluate('id')=='generationFailed'
 page.get_by_text('重试生成',exact=True).last.click()
 assert page.evaluate('id')=='creating'
results['browserErrors']=errs
print('rendered',len(set(results['rendered'])),'actions',len(results['log']),'problems',results['problems'][:10],'errors',errs[:2])
(ev/'coverage.json').write_text(json.dumps(results,ensure_ascii=False,indent=1),encoding='utf8')
b.close()
assert len(set(results['rendered']))==129 and not errs and not results['problems']

