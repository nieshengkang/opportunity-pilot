const shortMoney=n=>money(n).replace(/\.00$/,'')
const roleName={S:'销售',T:'售前技术',F:'财务',K:'知识管理员',P:'产品经理',X:'脱敏回放',O:'其他租户',N:'未登录'}
const nextAction=()=>{
 const d=db()
 if(role==='T'||role==='F')return activeTask(role)?['处理本人任务',role==='T'?'D06':'finance']:['回到销售查看进度',progress()]
 if(role!=='S')return ['返回销售工作台','D08']
 return ({new:['核对客户需求','D11'],confirmed:['核对部署方案','D12'],draft:calc().total>d.budget?['调整折扣','D13']:['核对报价','D04'],review:['切换至'+roleName[pendingRole()]+'待办',inbox(pendingRole())],approved:['进入交付中心','D07'],rejected:['创建修订','reviseForm'],expired:['创建修订','reviseForm'],revoked:['查看项目进度','withdrawn'],delivered:['查看交付文件','D24']})[d.status]||['返回销售工作台','D08']
}
function priceTable(t,tot){
 all('tbody tr',t).forEach((row,i)=>{
 const l=tot.lines[i],cells=row.cells
 if(!l)return
 const off=cells.length===7?1:0
 cells[1+off].textContent=l.qty+(off?' '+('个台套项'[i]):'')
 ;[l.price,l.net,l.tax,l.total].forEach((n,j)=>cells[2+off+j].textContent=money(n))
 })
 if(t.tFoot)[tot.net,tot.tax,tot.total].forEach((n,j)=>t.tFoot.rows[0].cells[2+j].textContent=(j===2?'¥ ':'')+money(n))
}
function drawQuote(){
 const d=db(),v=calc(),balance=d.budget-v.total
 const root=$('#workspace'),over=balance<0
 if(!$('.details table'))return
 priceTable($('.details table'),v)
 $('.hero .tag').textContent='V'+d.v+' '+statusName[d.status]
 const act=$('.hero .primary')
 if(d.status!=='draft'||over)act.textContent=d.status==='draft'?'调整折扣':d.status==='approved'?'申请交付':d.status==='delivered'?'查看文件':d.status==='rejected'||d.status==='expired'?'新建修订':'查看项目进度'
 all('.tile .big').forEach((el,i)=>{const [x,y]=money([v.total,d.budget,balance][i]).split('.');el.innerHTML=x+'<span>.'+y+'</span>';if(x.length>8)el.style.fontSize='24px'})
 const captions=all('.tile p')
 captions[0].innerHTML='折扣率　<b>'+d.discount+'%</b>'
 captions[1].textContent='已用　'+(v.total/d.budget*100).toFixed(2)+'%'
 captions[2].textContent=over?'超预算 · 不可送审':'预算内　余 '+(balance/d.budget*100).toFixed(2)+'%'
 if(over)$('.tile:last-child').style.setProperty('--accent','#be3e32')
 let offset=0
 all('.legend .item').forEach((item,i)=>{
 const pct=v.lines[i].total/v.total*100
 item.querySelector('b').textContent=money(v.lines[i].total);item.querySelector('em').textContent=pct.toFixed(1)+'%'
 const arc=all('.pie circle')[i];arc.setAttribute('stroke-dasharray',Math.max(0,pct-.48)+' '+(100-pct+.48));arc.setAttribute('stroke-dashoffset',-offset-.24);offset+=pct
 })
 $('.details .field').innerHTML=d.discount+'% '+I('chevron-down',16)
 if(!needsFinance())replaceText(root,{'技术、财务双审':'仅技术审核'})
 if($('.scrim')){
 if($('.scrim table'))priceTable($('.scrim table'),v)
 replaceText($('.scrim'),{'353,464.00':money(v.total),'8%':d.discount+'%','421cf87c…':d.digest,'V1':'V'+d.v,'草稿 · 不可交付':'仅预览 · 非交付文件'})
 if(D('noReviewer')&&!needsFinance())replaceText($('.scrim'),{'技术和财务各需一名有效受派人，彼此不同且不得为申请人。':'技术岗位需要一名有效受派人，不得为申请人。','财务岗位':'技术指派','符合要求':'待配置'})
 if(D('submitForm')&&!needsFinance()){
 all('.scrim .badge').forEach(n=>{if(n.textContent==='财务')n.remove()})
 replaceText($('.scrim'),{'两个岗位独立决定。全部同意后，仍需由销售申请交付。':'技术同意后，仍需由销售申请交付。'})
 }
 }
}
function trial(){
 const d=db(),compare=pn==='05',old=d.versions.at(-1)
 const prev=compare&&old?old.discount:d.discount
 const trialRate=compare?d.discount:(d.testRate??(d.discount===10?8:10))
 const version='V'+d.v
 const right=compare?stack(kv(['当前版本',badge(version+' '+statusName[d.status])],['修订原因',esc(d.change||'首次报价')],['价表与知识','PL-01　 /　 '+d.release],['报价版本数',d.versions.length+1]),note(old?'原审批不再适用':'首版报价','内容调整会创建新版本，旧决定不可沿用。'),link('查看历史')):stack('<label for="trialInput">试算折扣（%）</label><input id="trialInput" inputmode="decimal" value="'+esc(trialRate)+'" maxlength="6"><div class="row choiceRates">'+[5,8,10,11].map(x=>btn(x+'%')).join('')+'</div><div id="result"></div>')
 frame(hero(compare?'版本比较':'折扣试算',esc(d.title)+'<i></i>'+esc(d.code),compare?version:'不修改原稿',btn('返回方案报价','','arrow-left')),split(box(compare?'版本差异':'逐行比较','git-compare-arrows','<div id="diff" class="numbersLive"></div>'+foot('金额单位　人民币 / 元',link('计算依据'))),box(compare?'修订记录':'试算参数','calculator',right+foot(compare?'当前有效版本':'试算不会修改已保存报价',actions(compare?'核对新版':'新建修订')))))
 function update(){
 const value=compare?String(d.discount):$('#trialInput').value.trim()
 const action=$('.paper .primary')
 if(!compare)d.testRate=value
 if(!validRate(value)){
 $('#result').innerHTML=note('请输入 0%–10% 的折扣','最多两位小数。未计算新报价。','red');$('#diff').innerHTML=empty('pause','等待有效折扣','请修正右侧输入，原报价不受影响。','');action.disabled=true;return
 }
 const v=calc(+value),base=calc(prev),delta=v.total-base.total,balance=d.budget-v.total
 const sign=n=>(n>0?'+':'')+money(n)
 $('#diff').innerHTML=stack(metrics([(compare&&old?'V'+old.v:version)+' · 优惠 '+prev+'%','¥ '+shortMoney(base.total)],[(compare?version:'试算')+' · 优惠 '+value+'%','¥ '+shortMoney(v.total)],['含税差额',sign(delta)]),sheet(['产品与服务','原含税金额','新含税金额','差额（元）'],labels.map((s,i)=>[product(i),money(base.lines[i].total),money(v.lines[i].total),sign(v.lines[i].total-base.lines[i].total)]),[31,23,23,23],'numeric price'),note(+value>5?'技术、财务双审':'仅需技术审核','技术必审，优惠超过 5% 时追加财务审核。'))
 action.disabled=false
 if(!compare)$('#result').innerHTML=kv(['折后未税','¥ '+money(v.net)],['税额（13%）','¥ '+money(v.tax)],['含税总额','¥ '+money(v.total)])+note((balance<0?'超出预算 ':'预算剩余 ')+'¥ '+money(Math.abs(balance)),balance<0?'仅可保存草稿，禁止送审。':'可创建新修订，原审批随即失效。',balance<0?'red':'green')
 }
 if(!compare)$('#trialInput').oninput=update
 update()
}
function validRate(s){return /^\d{1,2}(\.\d{1,2})?$/.test(s)&&Number(s)<=10}
function reviseFields(){
 const d=db(),editing=pn==='05'
 const val=esc(any('invalid','quoteRange','reviseRange')?'11':d.testRate??d.discount)
 const fields=all('.formitem .control')
 fields[0].textContent='V'+d.v+'　·　'+statusName[d.status]
 fields[1].innerHTML='<input id="rate" aria-label="申请折扣" value="'+val+'" inputmode="decimal" maxlength="6">%'
 if(editing)fields[2].innerHTML='<textarea id="reason" aria-label="修订原因" maxlength="200" placeholder="说明本次修订的原因">'+esc(D('noReason')?'':d.reason||'调整优惠，重新核对预算与审批岗位。')+'</textarea>'
 const act=$('.footer .action button:last-child');act.disabled=false;act.className='primary'
 function recalc(){
 const raw=$('#rate').value.trim(),ok=validRate(raw)
 all('.ctrlerr').forEach(x=>x.remove());fields.forEach(el=>el.classList.remove('invalid'))
 const panel=all('.paper .box')[1]
 const out=ok?calc(+raw):null
 panel.innerHTML='<div class="panel-title spread"><h2>核算结果</h2></div>'+(ok?stack(kv(['含税预算','¥ '+money(d.budget)],['未税金额','¥ '+money(out.net)],['税额','¥ '+money(out.tax)],['含税总额','¥ '+money(out.total)]),out.total>d.budget?note('超出预算 ¥ '+money(out.total-d.budget),'可以创建草稿，不能送审。','red'):note('预算内','新版本需要重新审批。','green')):note('折扣应在 0%–10% 之间','请保留最多两位小数。不会生成正式报价。','red'))
 }
 $('#rate').oninput=recalc
 if(editing&&!D('noReason')||!validRate(String(val)))recalc()
}
function saveRevision(){
 const d=db(),raw=$('#rate').value.trim()
 if(!validRate(raw))return $('#rate').focus(),msg('请输入 0%–10% 的有效折扣')
 d.testRate=+raw
 if(!$('#reason'))return go('D13')
 const reason=$('#reason').value.trim()
 if(!reason)return $('#reason').focus(),msg('请填写修订原因')
 if(d.status==='delivered')return go('locked')
 d.versions.push({v:d.v,discount:d.discount,total:calc().total,status:d.status,reason:d.reason,decisions:{...d.decisions}})
 d.discount=+raw;delete d.testRate;delete d.delivery
 d.v++;d.status='draft';d.round=0;d.decisions={};d.reason='';d.change=reason;d.digest='OP'+d.code.slice(-3)+' · v'+d.v
 go('D05');msg('已创建 V'+d.v+' 草稿，旧版审批已失效')
}
function showVersions(){
 const d=db()
 popup('报价版本记录',stack(...[...d.versions,{...d,total:calc().total}].reverse().map(v=>slab('<h3>V'+v.v+'　'+(v.v===d.v?statusName[v.status]:'已替代 · '+statusName[v.status])+'</h3>折扣 '+v.discount+'%　·　含税 ¥ '+money(v.total)+(v.reason?'<br>驳回原因　'+esc(v.reason):'')))),'查看版本比较',()=>go('D05'))
}
function reviewLog(){
 const d=db()
 if(!d.round)return popup('审批记录',note('本版尚未送审','核对报价、预算和所需岗位后，由销售确认送审。'),'查看当前报价',()=>go('D04'))
 const lines=[['ok','销售提交 V'+d.v,'第 '+(d.round||1)+' 轮 · '+(needsFinance()?'技术及财务并行审批':'技术审批')]]
 for(const k of [...new Set([...Object.keys(d.decisions),...required()])]){
 const result=d.decisions[k]
 lines.push([result==='yes'?'ok':result==='no'?'warn':d.status==='review'?'':'off',roleName[k]+'　'+(result==='yes'?'已同意':result==='no'?'已驳回':d.status==='review'?'待处理':'已关闭'),result==='no'?esc(d.reason):'报价 V'+d.v+'　·　'+esc(d.digest)])
 }
 lines.push([d.status==='delivered'?'ok':'off','销售交付',d.status==='approved'?'可由销售申请':d.status==='delivered'?'已生成':'尚不可申请'])
 popup('审批记录',trace(...lines),d.status==='rejected'?'新建修订':'查看项目进度',()=>go(d.status==='rejected'?'reviseForm':'D26'))
}
function reviewDecision(yes){
 const d=db(),k=role,round=d.round,v=d.v
 if(!activeTask(k))return msg('任务已关闭，请返回待办')
 popup(yes?'确认同意'+roleName[k]+'审批？':'驳回报价 V'+v,stack(kv(['受派岗位',roleName[k]],['版本与轮次','V'+v+'　·　第 '+round+' 轮'],['核对摘要',esc(d.digest)]),yes?note('仅提交本岗位的决定','提交后不能重复决定。'):`<label for="rejectInput">驳回理由（必填）</label><textarea id="rejectInput" maxlength="100" placeholder="请说明销售需要调整的内容"></textarea>`),yes?'确认同意':'确认驳回',()=>{
 if(!activeTask(k)||d.round!==round||d.v!==v||d!==db()){msg('任务已变化，请重新核对');return}
 const reason=$('#rejectInput')?.value.trim()
 if(!yes&&!reason){$('#rejectInput').focus();$('#picker .noteerr').textContent='请填写 1–100 字的驳回理由';return false}
 decide(yes,reason)
 })
}
function decide(yes,reason){
 if(fire('decision'))return
 const d=db()
 if(!activeTask(role))return msg('本轮任务已处理，请勿重复提交')
 d.decisions[role]=yes?'yes':'no'
 if(!yes){d.status='rejected';d.reason=reason}
 else if(required().every(k=>d.decisions[k]==='yes'))d.status='approved'
 go('reviewHistory',role)
 msg(yes?'决定已记录。可切换岗位继续体验。':'已驳回，本轮其他待办同时关闭')
}


function paintBusiness(){
 const d=db(),v=calc(),balance=d.budget-v.total,qty=v.qty,counts=d.sites.map(x=>Math.ceil(x/20))
 const raw=`V${d.v} ${statusName[d.status]}`
 if(D('D08')){
 const before=['confirmed','new'].includes(d.status),next=nextAction()
 $('.welcome p').textContent=d.title+'　·　'+raw+'。'+(before?'请核对客户原话与园区数量。':d.status==='draft'?(balance<0?'报价超过预算，请先修订。':'请确认预算与送审岗位。'):d.status==='review'?'等待'+roleName[pendingRole()]+'处理。':d.status==='approved'?'全审已通过，请单独申请交付。':d.status==='delivered'?'文件已就绪，可按需取件。':'请查看最新版本和处理记录。')
 $('.welcome .primary').textContent=before?'继续核对需求':d.status==='draft'?'继续核对报价':'查看当前进度'
 $('.welcome .primary').dataset.jump=before?next[1]:d.status==='draft'?'D04':progress()
 $('.paper .badge').textContent=raw
 $('.nums').outerHTML=metrics(['含税报价',before?'待核价':'¥ '+shortMoney(v.total),'折扣 '+d.discount+'%'],['含税预算','¥ '+shortMoney(d.budget),'人民币'],['预算余额',before?'—':'¥ '+shortMoney(balance),before?'待核价':balance<0?'超出预算':'在预算内'])
 $('.steps').outerHTML=steps(['需求确认','部署方案','报价核对','审批','交付'],({new:0,confirmed:1,draft:2,review:3,rejected:3,approved:4,delivered:5})[d.status]??2)
 $('.bottom').innerHTML=note('审批规则',needsFinance()?'需技术和财务分别审核，销售不能自审。':'仅技术必审，销售不能自审。')
 }
 if(D('D02')){
 replaceText($('#workspace'),{'240':qty[0],'36万元':d.budget/10000+'万元','需求已确认':d.status==='new'?'待确认':'需求已确认','m-001':d.messageId||d.code})
 all('.metric strong')[2].innerHTML=shortMoney(d.budget)+'<em>元</em>'
 all('tbody tr').forEach((tr,i)=>tr.cells[1].textContent=d.sites[i]+' 个')
 if(d.status==='new'){replaceText($('#workspace'),{'三个园区已分别确认':'三个园区仍待确认','需求 V1 已确认':'需求待确认','总数与分项合计一致':'请核对原话','部署方案待核对':'需先确认需求'})}
 }
 if(pn==='12'){
 if(!any('sourceDenied','unconfirmed'))replaceText($('#workspace'),{'240':qty[0],'12 台':qty[1]+' 台','4 + 4 + 4':counts.join(' + '),'K1':d.status==='confirmed'?d.kb.release:d.release})
 if(all('.metric strong')[1])all('.metric strong')[1].innerHTML=qty[1]+'<em>台</em>'
 if(D('D12')&&d.status!=='confirmed')$('.hero .primary').textContent='查看报价'
 if(D('D12')&&(d.status==='confirmed'?d.kb.release:d.release)==='K2')replaceText($('#workspace'),{'控制器　→　平台':'控制器　⋯　平台','已发布的产品依赖路径':'客户明确要求统一平台','间接依赖成立':'平台需求已确认','K2 中读头通过控制器依赖平台。可按两段路径复核。':'K2 已撤边，依赖未知。根据原话保留平台。'})
 }
 if(pn==='20'){
 const query=work.query??(D('noEvidence')?'额外扩展模块容量':'每台控制器最多接入多少台读头？')
 $('.control').innerHTML='<input id="queryText" aria-label="检索资料" value="'+esc(query)+'">'+I('search')
 $('#queryText').onkeydown=e=>{if(e.key==='Enter')searchEvidence()}
 replaceText($('#workspace'),{'K1':d.kb.release})
 if(work.doc===1&&!D('noEvidence')){
 const doc=q.knowledge.documents[1]
 $('.slab').innerHTML='<h3>'+doc.title+'</h3><p class="padTop">'+doc.text+'</p><div class="spread padTop">'+sub('D2@1　 /　 第 2 页 · 第 3 段')+link('定位原文')+'</div>'
 $('.notice').outerHTML=note('统一管理按项目计一次','平台授权和安装分别计算一次。','green')
 all('.tablist span').forEach((e,i)=>e.classList.toggle('on',i===2))
 }
 }
 if(['04','05','13'].includes(pn)){
 if(any('reviseForm','noReason','reviseRange','invalid','quoteRange'))reviseFields()
 else if(any('D05','D13','budget'))trial()
 else drawQuote()
 }
 if(['06','23','26'].includes(pn)){
 const txt={'421cf87c…':d.digest,'V1':'V'+d.v,'需调整折扣':d.reason||'需调整折扣','353,464.00':money(v.total),'353,464':shortMoney(v.total),'360,000':shortMoney(d.budget),'6,536':shortMoney(balance),'8%':d.discount+'%','312,800.00':money(v.net),'40,664.00':money(v.tax)}
 replaceText($('#workspace'),txt)
 if(D('reviewHistory')&&d.decisions[role]==='no')replaceText($('#workspace'),{'已同意':'已驳回'})
 if($('.price'))priceTable($('.price'),v)
 if(role==='T'&&pn==='06'&&$('.nums')){
 $('.nums').outerHTML=metrics(['门禁读头',qty[0]+'<em>个</em>'],['控制器',qty[1]+'<em>台</em>'],['单台容量','20<em>个</em>'])
 all('.sheet tbody tr').forEach((tr,i)=>{tr.cells[1].textContent=d.sites[i]+' 个';tr.cells[3].textContent=counts[i]+' 台'})
 if(d.release==='K2')replaceText($('#workspace'),{'K1':'K2','控制器　→　统一管理平台':'控制器　⋯　统一管理平台（明确要求）'})
 }
 if(D('rejectForm')||D('reasonRequired'))$('.dialog .control').innerHTML='<textarea id="sampleReason" placeholder="填写驳回理由" maxlength="100">'+(D('rejectForm')?'需调整折扣':'')+'</textarea>'
 if(D('reasonRequired')){const n=$('.dialog button:last-child');n.disabled=false;n.className='primary'}
 if($('.diagram')&&role==='S'){
 const waiting=d.status==='review',approved=d.status==='approved',no=d.status==='rejected'
 const nodes=all('.node')
 required().forEach((k,i)=>{
 const el=nodes[i+1],decision=d.decisions[k]
 el.querySelector('.minor').textContent=decision==='yes'?'已同意':decision==='no'?'已驳回':waiting?'待处理 · 点击切换岗位':'已关闭'
 el.classList.toggle('chosen',activeTask(k))
 if(activeTask(k))el.dataset.jump=inbox(k)
 })
 if(!needsFinance()){nodes[2].querySelector('.minor').textContent='本轮无需财务审核';nodes[2].classList.remove('chosen');nodes[2].style.opacity='.66'}
 if(waiting||approved||no){
 const headline=waiting?'等待'+required().filter(k=>activeTask(k)).map(k=>roleName[k]).join('、')+'处理':approved?'全审通过':'本轮已驳回'
 $('.hero .badge').textContent=headline
 $('.hero .primary').textContent=nextAction()[0];$('.hero .primary').dataset.jump=nextAction()[1]
 const tip=$('.diagram').parentElement.querySelector('.notice')
 if(tip)tip.outerHTML=note(headline,waiting?'点击待处理节点，以该岗位身份查看任务并人工决定。':approved?'请由销售另行申请交付，不会自动发送。':esc(d.reason),approved?'green':no?'red':'')
 if(!needsFinance())replaceText($('.pair.branch'),{'两个岗位都同意后':'技术同意后','两位岗位都同意后':'技术同意后','两个岗位都通过后':'技术通过后'})
 if(approved){nodes[3].querySelector('.minor').textContent='可申请交付';nodes[3].dataset.jump='D07';replaceText($('.pair.branch'),{'审批中':'已批准','等待全员通过':'可申请交付'})}
 if(no&&d.decisions.T==='no')replaceText($('.pair.branch'),{'财务驳回':'技术驳回'})
 }
 }
 }
}
function searchEvidence(){
 work.query=$('#queryText').value.trim();work.doc=/平台|安装|部署|D2/i.test(work.query)?1:0
 go(!work.query||/容量|控制器|读头|门禁|手册|D1|平台|安装|部署|D2/i.test(work.query)&&!work.query.includes('额外')?'D20':'noEvidence')
}
function showDoc(i){
 const doc=q.knowledge.documents[i]
 popup(doc.title,stack(row(badge(doc.id),badge(db().release,'green'),sub('第 '+doc.page+' 页 · 第 '+doc.paragraph+' 段')),slab(doc.text),note('本租户授权资料','仅在当前有效的发布范围内使用。')),'已核对')
}
function businessClick(t,el){
 const d=db(),job=role==='T'?'D06':'finance'
 if(t.startsWith('D1@')||t.startsWith('D2@'))return showDoc(t.startsWith('D1')?0:1)
 if(pn==='20'&&['全部资料','设备选型','部署说明','清除检索条件'].includes(t)){work.doc=t==='部署说明'?1:0;work.query=['清除检索条件','全部资料'].includes(t)?'':t;go('D20');if(t==='设备选型')all('.tablist span').forEach((el,i)=>el.classList.toggle('on',i===1));return}
 if(el.closest('.choiceRates')){$('#trialInput').value=t.slice(0,-1);$('#trialInput').oninput();return}
 if(el.matches('.field'))return go('D13')
 if(el.matches('.step'))return go((all('.step').length===6?['D19','D03','D12','D04','D26','D07']:['D03','D12','D04','D26','D07'])[all('.step').indexOf(el)])
 switch(t){
 case '申请报价':
 if(d.status!=='confirmed')return go('exists')
 d.status='draft';d.release=d.kb.release;d.digest=d.code+' · v'+d.v;go('D04');return msg('已按园区计算数量并生成报价草稿')
 case '确认平台需求':return popup('核对平台需求',stack(slab(esc(d.request)),note('依赖关系未知','客户已明确提出统一平台需求，确认后保留 1 套平台。')),'确认保留',()=>{d.platformConfirmed=true;go('D12')})
 case '查看分园区数量':return popup('逐园区核对',sheet(['园区','读头','容量','控制器'],d.sites.map((n,i)=>['ABC'[i],n,20,Math.ceil(n/20)]))+note('各园区分别向上取整','控制器合计 '+calc().qty[1]+' 台。'),'已核对')
 case '检索':return searchEvidence()
 case '定位原文':return showDoc(work.doc||0)
 case '计算依据':return popup('计算依据',stack(note('冻结价表 PL-01','各行先将数量乘以未税单价，再按折扣计算未税金额，四舍五入到分。'),note('模拟税率 13%','每行税额单独四舍五入到分，按列合计。'),note('送审条件','折扣 0%–10%，含税总额不能超过预算。超过 5% 时需要技术和财务分别审批。')),'知道了')
 case '预览报价单':return go('quotePreview')
 case '提交审批':if(d.status!=='draft')return go('repeated');if(calc().total>d.budget)return msg('预算不足，请先修订折扣');return go('submitForm')
 case '确认送审':
 if(d.status!=='draft'||calc().total>d.budget)return go('D04')
 d.status='review';d.round++;d.decisions={};go('pending');return msg('已创建'+(needsFinance()?'技术和财务':'技术')+'审批任务')
 case '重新计算':case '创建修订':return saveRevision()
 case '新建修订':case '核对修订条件':return go('reviseForm')
 case '调整折扣':case '折扣试算':return go('D13')
 case '查看历史':case '版本记录':case '版本比较':return showVersions()
 case '审批记录':case '查看审批记录':return ['T','F'].includes(role)?viewHistory():reviewLog()
 case '刷新列表':case '待处理':case '我的待办':case '返回待办':case '受派待办':return go(inbox(role),role)
 case '处理记录':case '查看已处理':case '已处理':return viewHistory()
 case '任务进度':return activeTask(role)?go(role==='T'?'trackTech':'trackFin'):viewHistory()
 case '去审核':case '打开详情':case '打开受派任务':case '审批详情':case '重新读取受派快照':return activeTask(role)?go(job):viewHistory()
 case '同意':case '驳回':return reviewDecision(t==='同意')
 case '确认同意':return decide(true)
 case '确认驳回':if(!$('#sampleReason').value.trim())return msg('请填写驳回理由');return decide(false,$('#sampleReason').value.trim())
 case '返回核对':case '再核对':return go(job)
 case '查询原任务':return go(job),msg('已查询，本岗位尚未决定，请重新核对')
 case '查看只读结果':case '查看记录':case '查看只读记录':return ['T','F'].includes(role)?popup('本轮记录',kv(['受派岗位',roleName[role]],['版本','V'+d.v],['状态',d.decisions[role]==='yes'?'已同意':d.decisions[role]==='no'?'已驳回':'已关闭']), '返回待办',()=>go(inbox(role),role)):reviewLog()
 case '核对有效价表':return popup('有效价表核查',note('历史价表已失效','演练中重新取得有效的 PL-01 后，需核对报价并创建修订。'),'重新核价',()=>go('reviseForm'))
 case '重新验证身份':return popup('恢复演示身份',note('仅恢复本地合成账号','真实身份需通过可信入口验证。'),'返回销售工作台',()=>go('D08'))
 case '返回入口':case '回到入口':case '重新查询':return go('D08')
 case '关闭':case '取消':return go(pn==='20'?'D20':'D04')
 }
 const map={'工作台':'D08','商机管理':'D16','报价管理':'D04','审批进度':'D26','交付中心':'D07','销售工作台':'D08','商机列表':'D16','新建商机':'D17','客户历史':'D18','商机详情':'D19','角色与权限':'D01','项目概览':'D02','需求确认':'D03','部署方案':'D12','方案报价':'D04','项目进度':'D26','交付文件':'D07','智能工作台':'D09','需求分析':'D11','资料检索':'D20','协作回放':'D10','协作记录':'D22','查看项目进度':'D26','查看审批进度':'D26','查看全部阶段':'D02','查看需求':'D03','定位原话':'D11','查看部署方案':'D12','查看报价':'D04','返回需求':'D03','返回确认需求':'D03','返回需求确认':'D03','查看有效资料':'D20','人工核查':'D20','暂停选型':'D03','重新检索':'D20','检索资料':'D20','返回选型':'D12','选型依据':'D12','返回方案报价':'D04','返回报价':'D04','核对新版':'D04','打开报价':'D04','打开当前报价':'D04','查看最新报价':'D04','重新打开当前报价':'D04','返回交付文件':'D24','重新打开表单':'D17','查看文件':'D24','申请交付':'D07','返回工作台':'D08'}
 if(map[t])return go(map[t])
 msg('请在流程导航中选择下一步')
}
function viewHistory(){if(db().decisions[role])go('reviewHistory',role);else popup('已处理任务',note('暂无已处理任务','只有本人作出的决定会出现在这里。'),'返回待办',()=>go(inbox(role),role))}

