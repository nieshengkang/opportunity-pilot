from pathlib import Path
from playwright.sync_api import sync_playwright
import json,hashlib,sys
ev=Path(__file__).resolve().parent
root=ev.parents[3]
p=root/'design-system/atlas-prototype'
evidence=[]
history=(ev/'baseline.txt').read_text(encoding='utf-8-sig').splitlines()
for line in history:
    sha,name=line.split(' ',1)
    assert hashlib.sha256((root/name).read_bytes()).hexdigest()==sha.lower(),name
pw=sync_playwright().start()
browser=pw.chromium.launch(channel='chrome')
page=browser.new_page(viewport={'width':1600,'height':1052},offline=True,accept_downloads=True)
errors=[]
page.on('pageerror',lambda e:errors.append(str(e)))
page.set_default_timeout(4000)
src=p/('index.html' if 'source' in sys.argv else '商机智航-交互原型.html')
page.goto(src.as_uri())
def state():
    return page.evaluate('id')
def click(*labels):
    for t in labels:
        before=state()
        if t.startswith('#'):
            page.locator(t).first.click()
        else:
            page.get_by_text(t,exact=True).filter(visible=True).last.click()
        evidence.append([before,t,state()])
def check(k):
    assert state()==k,(k,state(),errors)
def shot(name):
    page.wait_for_function('Array.from(document.images).every(e=>e.complete && e.naturalWidth)')
    page.wait_for_timeout(220)
    page.screenshot(path=str(ev/(name+'.png')))
def lab(k):
    click('异常演练')
    page.locator('#labQuery').fill(k)
    click('#picker [data-id="'+k+'"]')
    check(k)
def resume():
    click('#pilotBar [data-tool=resume]')
def nxt():
    click('#pilotBar [data-tool=next]')
def main():
    check('D08')
    shot('home')
    click('新建商机','创建商机','核对并确认')
    check('D03')
    page.fill('#intake-0','79')
    assert page.locator('.hero .primary').is_disabled() and '239' in page.inner_text('#workspace')
    check('D03')
    page.fill('#intake-2','81')
    click('确认需求')
    check('D12')
    assert page.evaluate('live.calc().qty[1]')==13
    click('申请报价')
    check('D04')
    assert '13 台' in page.locator('.details').inner_text()
    click('折扣试算')
    page.fill('#trialInput','10.01')
    assert page.locator('#diff table').count()==0
    click('10%','新建修订','创建修订','核对新版')
    assert page.evaluate('db().v===2 && db().discount===10')
    click('模拟故障','确认送审时没有合格审批人','提交审批','确认送审')
    check('noReviewer')
    resume()
    check('submitForm')
    click('确认送审')
    check('pending')
    shot('review')
    nxt()
    click('去审核')
    assert '¥' not in page.inner_text('#workspace')
    click('模拟故障','提交决定后连接中断','同意','确认同意')
    check('decisionUnknown')
    click('查询原任务')
    check('D06')
    resume()
    click('同意','确认同意')
    check('reviewHistory')
    nxt()
    check('finList')
    click('去审核')
    assert 'D1@2' not in page.inner_text('#workspace')
    click('同意','确认同意')
    nxt()
    check('D26')
    shot('approved')
    click('进入交付中心','模拟故障','申请提交后结果未知','申请交付','确认申请')
    check('uncertain')
    shot('uncertain')
    click('查询原申请')
    check('completed')
    resume()
    check('deliveryForm')
    click('确认申请')
    page.wait_for_function("id==='completed'")
    click('查看交付文件')
    check('D24')
    shot('package')
    click('模拟故障','打开文件时访问权限被收回','预览')
    check('deniedFile')
    resume()
    check('D24')
    files={}
    for i in range(4):
        with page.expect_download() as download:
            page.get_by_text('下载',exact=True).nth(i).click()
        item=download.value
        files[item.suggested_filename]=item.path().read_bytes()
    manifest=json.loads(files['manifest.json'])
    assert len(files)==4 and len(manifest['files'])==3 and manifest['quote_revision']==2
    for f in manifest['files']:
        data=files[f['filename']]
        assert len(data)==f['size_bytes'] and hashlib.sha256(data).hexdigest()==f['sha256']
    print('E01-E09 ok, downloads',list(files),flush=True)
    page.reload()
    check('D24')
    click('异常演练')
    shot('exercises')
    page.keyboard.press('Escape')
    lab('budget')
    shot('trial')
    assert '4,990' in page.inner_text('#result')
    click('8%','新建修订','创建修订','核对新版')
    check('D04')
    resume()
    check('D24')
    assert page.evaluate('db().status==="delivered" && db().v===2')
    lab('D06')
    click('驳回','确认驳回')
    assert page.locator('#picker .noteerr').inner_text()
    page.fill('#rejectInput','重新确认安装条件')
    click('确认驳回')
    nxt()
    check('trackRejected')
    click('新建修订','创建修订','核对新版','提交审批','确认送审')
    assert page.evaluate("db().v===2&&db().status==='review'&&!Object.keys(db().decisions).length")
    lab('uncertain')
    click('查询原申请')
    check('completed')
    lab('generationFailed')
    click('重试生成')
    page.wait_for_function("id==='completed'")
    lab('expired')
    click('核对修订条件')
    check('reviseForm')
    lab('D17')
    click('创建商机','核对并确认')
    page.fill('#intake-5','400000')
    page.fill('#intake-4','5')
    click('确认需求','申请报价','提交审批')
    assert '财务' not in page.inner_text('.dialog')
    click('确认送审')
    nxt()
    click('去审核','同意','确认同意')
    assert page.evaluate("db().status==='approved' && !db().decisions.F")
    print('guards, recovery, single reviewer ok',flush=True)
    lab('D14')
    click('预览变更影响','提交审核','提交并切换至知识管理员','同意并构建','继续检查','执行检查')
    assert page.evaluate("db().kb.release==='K2'")
    shot('release')
    click('核对回退条件','确认回退')
    assert page.evaluate("db().kb.release==='K1'")
    lab('disconnected')
    click('从断点继续')
    check('resumed')
    print('E10 and reconnect ok',flush=True)
try:
    main()
    assert not errors,errors
    (ev/'journey.json').write_text(json.dumps(dict(browser=browser.version,entry=src.name,unchanged=len(history),steps=evidence,errors=errors),ensure_ascii=False,indent=1),encoding='utf8')
    print('PASS',len(evidence),'clicks',len(history),'unchanged')
except Exception:
    print(evidence[-5:],errors,page.inner_text('body')[-400:])
    raise
finally:
    browser.close()
    pw.stop()

