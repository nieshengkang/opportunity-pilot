// D04 provides the common graphics, navigation and fixed fixture. This file renders independent static moments.
const $ = s=>document.querySelector(s)
const I=ico
const art=(n,width=100)=>`<img alt="" src="ip/${n}.png" style="width:${width}px;height:${width}px;object-fit:contain">`
const glyph=(n,i=0,s=31)=>gem(n,...[['#6ec8ff','#1969f9'],['#b991ff','#8248e7'],['#5ce2cc','#00a18b'],['#ffcc76','#f9901c']][i%4], 'icon'+(++icn),s)
let icn=0, r, id, pn, role
const D=n=>id===n, any=(...a)=>a.includes(id)
const link=(s,icon='chevron-right')=>`<span class="a-link">${s}${I(icon,16)}</span>`
const btn=(s,k='',i='')=>s?`<button class="${k}" ${k=='disabled'?'disabled':''}>${i?I(i,17):''}${s}</button>`:''
const actions=(s,back='',i='',style='primary')=>`<div class="action">${btn(back)}${btn(s,style,i)}</div>`
const row=(...parts)=>`<div class="row gap">${parts.join('')}</div>`
const sub=t=>`<div class="minor">${t}</div>`
const badge=(s,k='')=>`<span class="badge ${k}">${s}</span>`
const slab=(txt,k='')=>`<div class="slab ${k}">${txt}</div>`
const block=(t,s)=>`<div><h3>${t}</h3>${sub(s)}</div>`
const split=(a,b,k='ratio grow')=>`<div class="pair ${k}">${a}${b}</div>`
const col=(...list)=>`<div class="col">${list.join('')}</div>`
const stack=(...list)=>`<div class="stack">${list.join('')}</div>`
const box=(title,icon,body,end='',cls='grow')=>`<div class="box panel ${cls}">${title?`<div class="spread panel-title"><h2>${glyph(icon,0,27)}${title}</h2>${end}</div>`:''}${body}</div>`
const note=(s,t='',k='')=>`<div class="notice ${k}">${I(k=='green'?'circle-check':k=='red'?'circle-alert':k=='amber'?'triangle-alert':'info',20)}<div>${t?'<strong>'+s+'</strong><p>'+t+'</p>':s}</div></div>`
const metrics=(...cells)=>`<div class="nums">${cells.map(([t,num,desc,ic],i)=>`<div class="metric"><div class="row">${glyph(ic||['file-text','boxes','shield-check','clock-3'][i],i,27)}${t}</div><strong>${num}</strong>${desc?sub(desc):''}</div>`).join('')}</div>`
const kv=(...pairs)=>`<div>${pairs.map(([k,v])=>`<div class="info-line"><span>${k}</span><span>${v}</span></div>`).join('')}</div>`
const foot=(text,acts)=>`<div class="footer">${sub(text)}${acts}</div>`
const assist=(pic,title,desc,cta='',w=106)=>`<div class="miniArt">${art(pic,w)}<div><h3>${title}</h3><p>${desc}</p>${cta?link(cta):''}</div></div>`
const square=(icon,n=0)=>`<div class="square" style="background:${['#ecf4ff','#f4efff','#e8f9f6','#fff5e6'][n%4]}">${glyph(icon,n,30)}</div>`
const list=(...rows)=>`<div>${rows.map(([ic,t,s,end],i)=>`<div class="horizontal">${products[ic]?'<div class="square"><img src="'+products[ic]+'"></div>':square(ic,i)}<div class="grow"><h3>${t}</h3>${sub(s)}</div>${end||''}</div>`).join('')}</div>`
const trace=(...rows)=>`<div class="trace">${rows.map(([k,t,desc])=>`<div class="trace-row"><div class="tick ${k}">${I(k=='ok'?'check':k=='warn'?'circle-alert':k=='off'?'lock-keyhole':'clock-3',17)}</div>${block(t,desc)}</div>`).join('')}</div>`
const tabs=(arr,n=0)=>`<div class="tablist">${arr.map((s,i)=>'<span class="'+(i===n?'on':'')+'">'+s+'</span>').join('')}</div>`
const field=(label,v,opt='',after='',err='')=>`<div class="formitem"><label>${label}</label><div class="control ${opt} ${err?'invalid':''}">${v||'<span class="muted">请填写</span>'}${after?sub(after):''}</div>${err?'<div class="ctrlerr">'+err+'</div>':''}</div>`
const sheet=(cols,lines,widths=[],cls='')=>`<table class="sheet ${cls}"><colgroup>${widths.map(n=>'<col style="width:'+n+'%">').join('')}</colgroup><thead><tr>${cols.map(c=>'<th>'+c+'</th>').join('')}</tr></thead><tbody>${lines.map(line=>'<tr>'+line.map(c=>'<td>'+c+'</td>').join('')+'</tr>').join('')}</tbody></table>`
const steps=(arr,cur)=>`<div class="steps panel">${arr.map((t,i)=>(i?'<div class="join '+(cur>=i?'done':'')+'"></div>':'')+`<div class="step ${i<cur?'done':i==cur?'now':''}"><b>${i<cur?I('check',18):i+1}</b>${t}</div>`).join('')}</div>`
const flow=i=>steps(['商机建档','需求确认','部署方案','方案报价','人工审批','交付取件'],i)
const empty=(pic,t,s,b,other='')=>`<div class="empty">${art(pic,195)}<div class="title">${t}</div><p>${s}</p><div class="row">${actions(b,other)}</div></div>`
const veil=(t,content,cta,cancel='取消',k='primary',w=590)=>`<div class="scrim"><div class="dialog" style="width:${w}px"><div class="spread"><div class="title">${t}</div>${I('x',22)}</div>${content}<div class="footer">${btn(cancel)}${btn(cta,k)}</div></div></div>`
const hero=(t,caption,tag='',act='',tone='')=>`<div class="hero spread">${sky}<div class="row" style="gap:16px">${shield}<div><div class="row" style="gap:12px"><h1>${t}</h1>${tag?badge(tag,tone):''}</div><div class="row idrow">${caption}<i></i>合成演示</div></div></div><div>${act}</div></div>`
const frame=(head,content,modal='')=>{find('workspace').innerHTML=head+'<div class="paper">'+content+'</div>';if(modal)document.body.insertAdjacentHTML('beforeend',modal)}
const project='三园区门禁项目<i></i>ACME<i></i>OP-001'
const quote='三园区门禁项目<i></i>OP-001<i></i>报价 V1'
const namesById={S:'林知远',O:'其他销售',T:'售前技术',F:'财务',K:'知识管理员',P:'产品经理',X:'脱敏回放',N:'身份验证'}
const shell=()=>{
 const audit='TF'.includes(role), know='PK'.includes(role), masked='NO'.includes(role)
 const sideItems=masked?['工作台']:audit?['受派待办','审批详情','任务进度','处理记录']:know?['企业知识库','变更影响','发布记录']:role=='X'?['运行与评测']:(['09','10','11','20','22'].includes(pn)?['智能工作台','需求分析','资料检索','协作回放','协作记录']:['08','16','17','18','19','01'].includes(pn)?['销售工作台','商机列表','新建商机','客户历史','商机详情','角色与权限']:['项目概览','需求确认','部署方案','方案报价','版本比较','项目进度','审批记录','交付文件'])
 const index=masked?0:audit?(D('reviewHistory')?3:pn=='23'?0:pn=='26'?2:1):know?(pn=='21'?1:any('kbPublished','kbRolled','kbRollback','kbRollbackFailed')?2:0):role=='X'?0:({'08':0,'16':1,'17':2,'18':3,'19':4,'01':5,'02':0,'03':1,'12':2,'04':3,'13':3,'05':4,'26':5,'07':7,'24':7,'09':0,'11':1,'20':2,'10':3,'22':4})[pn]
 const navs=masked?['工作台']:audit?['受派待办','审批记录']:know?['知识管理','版本记录']:role=='X'?['演练记录']:['工作台','商机管理','报价管理','审批进度','交付中心']
 const active=navs.length<5?0:['07','24'].includes(pn)?4:pn=='26'?3:['04','05','13'].includes(pn)?2:['08','01','09','10','11','20','22'].includes(pn)?0:1
 $('nav').innerHTML=navs.map((s,i)=>`<div class="row ${i===active?'on':''}">${I(['layout-dashboard','briefcase-business','receipt-text','clipboard-check','package'][i])}${s}</div>`).join('')
 if(role!=='S')$('.tools').innerHTML=I('circle-help',21)+'<div class="line"></div><div class="person"><span class="square" style="width:36px;height:36px;border-radius:50%">'+I('user-round')+'</span>'+namesById[role]+I('chevron-down',15)+'</div>'
 const sideIcons=['layout-dashboard','clipboard-list','boxes','file-spreadsheet','git-compare-arrows','route','history','folder-open']
 find('side').innerHTML='<div class="space">'+(audit?'审批工作区':know?'知识治理':masked?'导航':sideItems.length==8?'项目导航':role=='X'?'脱敏样例':'工作区')+'</div>'+sideItems.map((s,i)=>(i===5?'<div class="rule"></div><div class="space">'+(sideItems.length==8?'审批与交付':'身份')+'</div>':'')+`<a class="${i===index?'active':''}">${I(sideIcons[i],20)}${s}${i===index?I('chevron-right',16):''}</a>`).join('')+city+'<div class="row collapse">'+I('panel-left')+'收起菜单</div>'
}
const welcome=(t,s,pic,act)=>`<div class="welcome">${sky}${art(pic,229)}<div><h1>${t}</h1><p>${s}</p>${act}</div></div>`
const original=a.request
const shortText=original.replace('各园区 80 个，','')
const siteInfo=(uneven=false)=>sheet(['园区','读头数量','单台容量','控制器'],[0,1,2].map(i=>['园区 '+ 'ABC'[i],(uneven?79+i:80)+' 个','20 个',uneven&&i==2?'5 台':'4 台']),[26,23,26,25],'numeric')
const product=(i)=>`<div class="row"><div class="square"><img src="${products[['reader','board','platform','kit'][i]]}"></div>${labels[i]}</div>`
const productRows=()=>list(['reader','门禁读头','需求 V1 · 三个园区','240 个'],['board','控制器','每台接入 20 个读头','12 台'],['platform','统一管理平台','项目统一授权','1 套'],['kit','安装调试','按项目计一次','1 项'])
const formMoney='¥ 353,464.00'
const scope=()=>kv(['客户编号','ACME'],['商机编号','OP-001'],['负责人','林知远'],['预算（含税）','¥ 360,000.00'])
const actionsList=()=>list(['scan-text','核对客户原话','确认原话与提取字段一致',link('需求分析')],['boxes','查看选型依据','回看控制器容量与平台依赖',link('部署方案')],['calculator','比较不同折扣','试算不会改动已保存的报价',link('折扣试算')])
const rights=()=>note('仅展示本人商机','切换身份后重新检查访问范围。')
function sales(){
 if(D('D08')){
 frame(hero('销售工作台','销售空间<i></i>我的项目','',actions('新建商机','','plus')),welcome('林知远，欢迎回来','三园区门禁项目已完成核价。确认预算与送审岗位后，即可提交审批。','greet',actions('继续核对报价','查看项目进度','arrow-right'))+
 split(box('当前商机','briefcase-business',stack(`<div class="spread"><div class="row"><div class="title">三园区门禁项目</div>${badge('V1 草稿','amber')}</div>${link('商机详情')}</div>`,sub('ACME　 /　 OP-001　 /　 销售负责人　林知远'),metrics(['含税报价','¥ 353,464','折扣 8%'],['含税预算','¥ 360,000','人民币'],['预算余额','¥ 6,536','在预算内']),`<div class="spread"><h3>项目进度</h3>${link('查看全部阶段')}</div>`,steps(['需求确认','部署方案','报价核对','审批','交付'],2)),link('商机列表'))+'' ,box('常用操作','layout-dashboard',actionsList()+'<div class="bottom">'+note('送审前确认','需技术和财务分别审核，销售不能自审。')+'</div>'),'ratio grow'));return}
 if(D('D01')){frame(hero('角色与权限','工作区<i></i>当前登录身份','只读'),split(box('当前身份','shield-check',stack(assist('pilot','林知远 · 销售','当前工作区仅展示本人商机。身份由可信入口确定。'),kv(['所属租户','t_demo'],['成员编号','sales_1'],['身份状态',badge('有效','green')],['访问范围','本人持有的商机']),note('需要其他权限？','请联系所在企业的成员管理员。助手不能切换或授予角色。'))),box('各岗位的操作范围','users',list(['briefcase-business','销售','维护本人商机、核价、送审和申请取件',badge('当前身份')],['boxes','售前技术','核查本人受派的数量与选型证据',''],['coins','财务','核查受派报价的价格、折扣与税费',''],['git-branch','产品经理','提交知识变更并说明影响',''],['shield-check','知识管理员','独立审核、授权发布与回退',''])+'<div class="bottom">'+note('岗位之间不共享审批权','提交人不能自审，技术与财务不能互相代审。','amber')+'</div>'),'grow'));return}
 if(any('D16','D18','other','acctEmpty')){
 const hist=D('D18'),zero=any('other','acctEmpty')
 frame(hero(hist?'客户历史':'我的商机',hist?'客户编号　ACME':'销售空间<i></i>本人可见','',hist?btn('返回商机列表','','arrow-left'):actions('新建商机','','plus')),
 box(hist?'相关商机':'商机列表','folders',row(`<div class="control" style="width:320px">${D('acctEmpty')?'ACME-2':hist?'ACME':sub('输入客户编号')}${I('search')}</div>`,btn('查询','primary'),btn('清空筛选'))+
 (zero?empty('search',D('other')?'当前身份下暂无商机':'未找到匹配的商机',D('other')?'只展示当前工作区内由你负责的商机。':'检查客户编号，或清除筛选后查看全部本人商机。',r.next):`<div class="padTop">${sheet(['商机名称','客户编号','预算（含税）','需求状态','报价进度','操作'],[['三园区门禁项目'+sub('OP-001'),'ACME','¥ 360,000.00',badge('已确认','green'),badge('V1 草稿','amber'),link('查看详情')]], [25,15,18,14,15,13])}</div><div class="padTop spread">${sub('共 1 条记录')}${badge('1')}</div>`+ '<div class="bottom">'+assist('pilot',hist?'同一客户的项目分别管理':'从客户原话开始','新建时保留原始消息编号，后续可以回到对应商机核对需求。','新建商机',120)+'</div>'),badge('仅本人')))
 return}
 if(pn=='17'){
 let bad=D('acctError')
 frame(hero('新建商机','商机管理<i></i>录入客户原话','未保存',btn('返回商机列表','','arrow-left')),split(box('基础信息','folder-open',stack(`<div class="formgrid">${field('商机名称','三园区门禁项目')}${field('客户编号','ACME')}${field('含税预算',bad?'0':'360,000.00','','CNY',bad?'请输入大于 0 的金额':'')}${field('原话编号',bad?'':'m-001','','',bad?'请填写原始消息编号':'')}</div>`,field('客户原话',original,'textbox'),note('建档后仍需确认需求','保存客户原话后，逐项核对园区数量、平台、服务与折扣。'))+foot('商机归属当前销售',actions('创建商机','取消','plus'))),box('录入提示','clipboard-list',assist('greet','保留原话，便于复核','请使用客户提供的数量和预算。未明确的园区分布可以稍后追问。')+list(['user-round','负责人','林知远 · sales_1'],['coins','预算口径','人民币，含税总额'],['file-text','来源记录','保留消息编号和完整描述'])+'<div class="bottom">'+rights()+'</div>')),D('requestConflict')?veil('本次内容与首次提交不一致',stack(note('没有覆盖首次建档结果','同一个请求不能用于创建不同内容。请先检查已有商机。','amber'),slab('原话编号　 m-001<br>本次表单内容仍保留在当前页面。')),'查看首次结果','返回编辑'):'');return}
 if(D('D02')){
  const panels=stack(metrics(['园区数量','3<em>个</em>'],['门禁读头','240<em>个</em>'],['项目预算','36<em>万元</em>']),'<div class="spread padTop"><h3>部署范围</h3>'+badge('全新部署')+'</div>',sheet(['区域','读头数量','管理方式','服务'],['A','B','C'].map(l=>['园区 '+l,'80 个','统一平台','含安装调试']),[20,24,28,28]),note('三个园区已分别确认','按园区核查容量，平台与安装按项目各计一次。','green'))
  frame(hero('三园区门禁项目','ACME<i></i>OP-001<i></i>林知远','需求已确认',actions('查看需求','商机详情','arrow-right'),'green'),flow(2)+split(box('项目概览','building-2',panels+foot('客户原话 m-001',link('定位原话')),link('客户历史')),box('项目动态','history',trace(['ok','商机建档','ACME · OP-001'],['ok','需求 V1 已确认','总数与分项合计一致'],['','部署方案待核对','核对产品数量及来源'])+'<div class="bottom">'+assist('inspect','下一步，核对选型','依据当前授权资料确认设备依赖与容量。','查看部署方案')+'</div>')));return
 }
 const draft=D('acctDraft'),detail=pn=='19'
 frame(hero('三园区门禁项目','ACME<i></i>OP-001<i></i>林知远',draft?'需求待补充':'需求已确认',actions(draft?'补充需求':detail?'生成部署方案':'查看需求','客户历史','arrow-right'),draft?'amber':'green'),flow(draft?1:2)+split(box(detail?'商机详情':'项目范围','briefcase-business',stack(metrics(['园区','3<em>个</em>'],['读头','240<em>个</em>'],['预算','36<em>万元</em>']),slab((draft?shortText:original),'quoteText'),draft?note('还需要各园区的数量','草稿已保存。请追问各园区分别安装多少读头。','amber'):kv(['各园区读头数','A　80 个　 /　 B　80 个　 /　 C　80 个'],['部署类型','全新部署'],['统一管理平台与安装服务','均需要'],['申请折扣','8%'])),link('查看原话')),box('商机信息','building-2',scope()+'<div class="sep"></div>'+trace(['ok','商机已建档','客户原话 m-001 已保存'],[draft?'warn':'ok',draft?'等待分布确认':'需求 V1 已确认',draft?'不根据总数推算':'可用于下一步选型'])+'<div class="bottom">'+assist(draft?'pause':'inspect',draft?'暂缓报价':'下一步，核对产品',draft?'确认数量后再继续。':'逐园区计算，核对引用来源。')+'</div>')))}

const manualNote='仅使用已发布且当前有权查看的资料。'
const sources=()=>list(['book-open','门禁设备选型手册','D1@2　·　第 4 页，第 2 段',badge('K1','green')],['book-open','多园区部署说明','D2@1　·　第 2 页，第 3 段',badge('K1','green')])
function requirements(){
 if(pn=='09'){
 const match=D('matched'),none=D('noMatch'),busy=D('analyzing')
 frame(hero('智能工作台','销售空间<i></i>会话 m-001','辅助识别',btn('手动选择商机','','folders')),split(box('识别客户需求','sparkles',stack(slab('<h3>要处理哪一笔商机？</h3>先核对客户原话，再选择商机。确认关联前，不会修改任何项目。'),field('客户原话',original,'textbox focus'),row(badge('人民币'),badge('含税预算 36 万元'),badge('3 个园区')),sub('本次消息编号　m-001　 ·　 来源为销售录入'))+foot('识别结果需要你确认。',actions(busy?'取消识别':'识别商机','','scan-text'))),box('匹配结果','briefcase-business',match?stack(note('找到一笔候选','根据客户编号和项目名称匹配。'),slab('<h3>三园区门禁项目</h3>ACME　 /　 OP-001'),scope())+foot('待确认',actions('确认关联','重选')):empty(none?'search':busy?'inspect':'pilot',none?'没有匹配的商机':busy?'正在匹配商机':'等待识别',none?'可以手动选择，或用当前原话新建商机。':busy?'正在核对本人可见项目，尚未得到匹配结果。':'识别后，可在这里核对候选信息。',none?'新建商机':''),badge(match?'1 条候选':busy?'处理中':'本次会话'))));return}
 if(pn=='20'){
 const emptyResult=D('noEvidence'),show=D('originalEvidence')
 const excerpt=q.knowledge.documents[0]
 frame(hero('资料检索','选型依据<i></i>发布 K1','已授权','', 'green'),split(box('企业资料','file-search',stack(row('<div class="control grow focus">'+(emptyResult?'额外扩展模块容量':'每台控制器最多接入多少台读头？')+I('search')+'</div>',btn('检索','primary','search')),tabs(['全部资料','设备选型','部署说明']),emptyResult?'':note('每台控制器最多接入 20 个读头','各园区独立核算，分别向上取整。','green'),emptyResult?'':slab('<h3>门禁设备选型手册　'+badge('生效中','green')+'</h3><p class="padTop">'+excerpt.text.replace('20 台读头','<mark>20 台读头</mark>')+'</p><div class="spread padTop">'+sub('D1@2　 /　 第 4 页 · 第 2 段')+link('定位原文')+'</div>'))+(emptyResult?empty('search','没有可验证的依据','当前范围内没有匹配段落，不能据此推断设备能力。','清除检索条件'):'<div class="bottom">'+note('检索范围','已排除旧版容量说明。仅显示本租户授权的生效资料。')+'</div>')),box('引用范围','shield-check',assist('search','每条引用都可以回查','核对文档编号、版本和段落，再决定是否采用。','',129)+kv(['发布版本','K1'],['可见范围','本租户授权资料'],['生效条件','已发布且有效'])+(emptyResult?'':sources()))),show?veil('门禁设备选型手册',stack(row(badge('D1@2'),badge('K1','green'),sub('第 4 页 · 第 2 段')),slab(excerpt.text,'quoteText'),note('当前租户授权范围','仅引用当前有效段落。')),'返回选型','关闭','primary',710):'');return}
 if(pn=='12'){
 const bad=!D('D12'),unknown=D('unknown'),unconfirmed=D('unconfirmed')
 const msg={sourceConflict:'两份依据给出的容量结论不一致。需要人工确认有效资料。',sourceMissing:'未找到对应段落。请核对发布版本和页段后再生成。',sourceDenied:'当前身份无权查看此来源。已隐藏原文和相关推断。',evidence:'原容量资料已失效。不能沿用旧版的接入上限。',unknown:'K2 已撤销控制器到平台的依赖。客户明确要求统一平台，仍保留 1 套。',unconfirmed:'请先由销售确认最新需求，再进行产品匹配和数量核算。'}
 frame(hero('部署方案',project,bad?'待核查':'方案 V1',actions(bad?r.next:'申请报价',bad?'返回需求':'查看需求','arrow-right'),bad?'amber':'green'),flow(2)+split(box('产品与服务','boxes',unconfirmed?empty('pause','需求尚未确认',msg[id],'返回需求确认'):stack(bad?note(r.title,msg[id],'amber'):metrics(['读头总数','240<em>个</em>'],['控制器','12<em>台</em>'],['单台容量','20<em>个读头</em>']),sheet(['产品与服务','数量','计算依据','核对结果'],labels.map((t,i)=>[product(i),['240 个',bad&&!unknown?'待核查':'12 台','1 套','1 项'][i],['按已确认的分园区需求',bad&&!unknown?'等待有效容量依据':'4 + 4 + 4，按园区取整','客户已明确要求统一平台','整个项目计一次'][i],bad&&i===1&&!unknown?badge('待核查','amber'):unknown&&i===2?badge('明确需求'):badge('已核对','green')]),[29,14,38,19]))+foot(bad?'暂不自动确认选型。':'依据需求 V1 和知识发布 K1。',link('查看分园区数量'))),box('依赖与引用','git-branch',stack(unconfirmed||D('sourceDenied')?slab('<h3>依赖路径暂不可用</h3>'+sub(unconfirmed?'需确认需求版本':'当前资料不在可见范围内')):slab('<h3>读头　→　控制器　'+(unknown?'⋯':'→')+'　平台</h3>'+sub(unknown?'关系未知，需核对明确需求':unconfirmed?'尚未匹配产品':'已发布的产品依赖路径')),bad?assist('search',unconfirmed?'先确认需求':'请核对引用范围',msg[id]):sources(),bad?note('后续操作',r.recovery+'，再从当前步骤继续。'):note('间接依赖成立','K1 中读头通过控制器依赖平台。可按两段路径复核。','green'))+foot(bad?'未创建报价':'本租户 · 已授权',link('检索资料')))));return}
 if(pn==='11'){
  const lack=D('clarification')
  const info=[['园区读头分布',lack?badge('待追问','amber'):'80 / 80 / 80',lack?'未提及':'各园区 80 个'],['读头总数','240 个','共装 240 个读头'],['预算口径','360,000.00','预算 36 万元含税'],['币种','人民币','元'],['统一平台','需要','需要统一平台'],['安装服务','需要','和安装服务'],['申请折扣','优惠 8%','打九二折']]
  const quoteText=(lack?shortText:original).replace('240 个读头','<mark>240 个读头</mark>').replace('各园区 80 个','<mark>各园区 80 个</mark>').replace('九二折','<mark>九二折</mark>')
  frame(hero('需求分析',project,lack?'待追问':'待核对',actions(lack?'补录分布':'核对并确认','返回会话','arrow-right'),lack?'amber':''),split(box('提取字段与依据','scan-text',stack(note(lack?'还缺各园区的数量':'请对照客户原话核查','提取结果只供参考。确认前，不写入已确认的需求版本。',lack?'amber':''),sheet(['需求字段','提取结果','原文片段'],info,[30,32,38]))+foot('原始消息 m-001',link('编辑草稿')),badge(lack?'6 / 7 项':'7 / 7 项','gray')),box('客户原话','messages-square',stack(slab(quoteText,'quoteText'),kv(['客户','ACME'],['消息编号','m-001']),assist(lack?'pause':'inspect',lack?'建议追问':'折扣换算',lack?'请问三个园区分别安装多少个读头？':'按原价的 92% 计，即优惠 8%。'))+foot('原话只读',link('返回会话')))));return
 }
 const extract=pn==='11',missing=any('missing','clarification'),mismatch=D('acctMismatch'),uneven=D('uneven'),err=D('requestDiscount'),stop=missing||mismatch||err,confirmed=D('D03')
 const txt=missing?shortText:uneven?original.replace('各园区 80 个','三个园区分别为 79、80、81 个'):original
 const hint=missing?'请问三个园区各需要安装多少个读头？':mismatch?'当前合计 239 个，少 1 个。请核对原话。':err?'折扣只能在 0%–10% 之间，不保存越界值。':uneven?'每个园区分别向上取整，4 + 4 + 5 共需 13 台控制器。':extract?'已提取 7 个需求字段。请逐一核对来源并确认。':'分项合计与总数一致，已确认需求 V1。'
 frame(hero(extract?'需求分析':'需求确认',project,confirmed?'已确认':stop?'待补充':'待核对',actions(confirmed?'核对部署方案':stop?'保存草稿':'确认需求',confirmed?'新建需求版本':'返回商机','arrow-right',err||mismatch?'disabled':'primary'),confirmed?'green':'amber'),
 split(box('客户原话','messages-square',stack(slab(txt.replace('240 个读头','<mark>240 个读头</mark>').replace('各园区 80 个','<mark>各园区 80 个</mark>'),'quoteText'),kv(['原话编号','m-001'],['来源','销售录入'],['客户编号','ACME']),assist(missing?'pause':'inspect',missing?'建议追问':'核对原始表述',missing?hint:'优惠 8% 即按原价的 92% 计算。数量分配需要客户明确说明。','',109))+foot('原文只读',link('返回商机'))),box('需求字段','list-checks',stack(note(stop?r.title:confirmed?'需求核对完成':'请核对以下内容',hint,stop?'amber':confirmed?'green':''),row(...[0,1,2].map(i=>field('园区 '+ 'ABC'[i],missing?'':uneven?79+i:mismatch&&i==0?'79':'80',missing||mismatch?'invalid':confirmed?'read':'','个'))),row(field('读头总数','240','','个'),field('折扣申请',err?'11':'8',err?'invalid':'','%')),row(field('含税预算','360,000.00'),field('币种','人民币 CNY','read')),row(field('统一管理平台','需要','',I('chevron-down',16)),field('安装服务','需要','',I('chevron-down',16))))+foot('全新部署　 ·　按园区核算',stop?badge('暂不报价','amber'):badge('分项合计 240 个','green')),badge('需求 V1')),'grow'),D('draftConflict')?veil('草稿已在其他窗口更新',stack(note('本次保存未生效','请对照最新版本后再确认，不会覆盖其他窗口的修改。','amber'),kv(['当前编辑','需求 V1'],['最新版本','需求 V2'])),'读取最新版本','返回核对'):'')
}

const priceLine=(i,discount)=>Math.round([192000,55200,68000,24800][i]*(100-discount)*1.13)/100
const totals=(disc=8)=>kv(['未税原价','¥ 340,000.00'],['折扣优惠（'+disc+'%）','− ¥ '+money(3400*disc)],['折后未税','¥ '+money(3400*(100-disc))],['税额（13%）','¥ '+money(442*(100-disc))],['含税总额','<b class="blue">¥ '+money(3842*(100-disc))+'</b>'])
const quoteGrid=()=>sheet(['产品与服务','数量','未税单价','折后未税','税额','含税小计'],c.lines.map((l,i)=>[product(i),l.qty,money(pr.items[i].unit_price_excl_tax),money(l.net),money(l.tax),money(l.gross)]),[25,9,16,17,15,18],'numeric price')
function pricing(){
 const compare=pn=='05',trial=pn=='13',wrong=any('invalid','reviseRange','quoteRange'),over=any('budget','blockedBudget'),blocked=any('oldPrice','exists','repeated','locked','noReviewer')
 if(any('quotePreview','submitForm','noReviewer','repeated','exists')){
   find('workspace').innerHTML=startD04
   let dialog
   if(D('quotePreview')) dialog=veil('报价单预览　'+badge('草稿 · 不可交付','amber'),stack(row(block('三园区门禁项目','ACME　 /　 OP-001　 /　 V1')),quoteGrid(),`<div class="spread">${sub('PL-01　 ·　 优惠 8%　 ·　 税率 13%')}<div class="title">合计　¥ 353,464.00</div></div>`),'返回报价','关闭','primary',1040)
   else if(D('submitForm'))dialog=veil('确认提交审批',stack(note('送审后锁定本版内容','修改需求、选型或折扣需新建修订，再次送审。'),kv(['申请项目','三园区门禁项目'],['版本与金额','V1　 /　 ¥ 353,464.00'],['内容摘要','421cf87c…'],['申请折扣','8%'],['所需岗位',badge('技术')+'　'+badge('财务')]),sub('两个岗位独立决定。全部同意后，仍需由销售申请交付。')),'确认送审')
   else dialog=veil(r.title,stack(note(r.summary,D('noReviewer')?'技术和财务各需一名有效受派人，彼此不同且不得为申请人。':D('exists')?'同一商机保留一条报价版本链。请打开当前报价后再修订。':'原轮次仍有效，请查看现有任务进度。','amber'),D('noReviewer')?kv(['技术岗位',badge('符合要求','green')],['财务岗位',badge('人数不符','red')]):kv(['商机编号','OP-001'],['报价版本','V1'],['状态',D('repeated')?'第 1 轮 · 审批中':'草稿'])),D('noReviewer')?'返回报价':r.next,'关闭')
   document.body.insertAdjacentHTML('beforeend',dialog)
   return
 }
 const disc=over?5:10, newTotal=3842*(100-disc)
 const delta=newTotal-gross
 const advice=over?'超出预算 ¥ 4,990.00':'预算剩余 ¥ 14,220.00'
 const leftPane=box(compare?'版本差异':'逐行比较','git-compare-arrows',stack(metrics(['V1 · 优惠 8%',formMoney],[(compare?'V2':'试算')+' · 优惠 '+disc+'%','¥ '+money(newTotal)],['含税差额',(over?'+':'−')+' ¥ '+money(Math.abs(delta))]),sheet(['产品与服务','V1 含税金额',compare?'V2 含税金额':'试算金额','差额（元）'],labels.map((s,i)=>[product(i),money(c.lines[i].gross),money(priceLine(i,disc)),`<span class="${over?'red':'green'}">${over?'+':'−'}${money(Math.abs(priceLine(i,disc)-c.lines[i].gross))}</span>`]),[30,24,24,22],'numeric'),note(compare?'原批准不再有效':advice,compare?'V1 已被替代。V2 为独立草稿，送审后再创建技术与财务任务。':over?'不得应用超支结果，原报价不变。':'较 V1 减少 7,684 元，仍需技术与财务双审。',over?'red':compare?'amber':'green'))+foot('人民币 / 元　·　按行舍入，模拟税率 13%',link('计算依据')),badge(compare?'V1 → V2':'试算 · 未写入'))
 const edit=any('reviseForm','noReason','reviseRange')
 if(edit||wrong||D('oldPrice')||D('locked')){
 const locked=D('locked'),stale=D('oldPrice')
 const val=wrong?'11':locked||stale?'8':'10'
 const input=stack(field('当前报价',locked?'V1　 ·　 已交付':'V1　 ·　 方案 V1','read'),field('申请折扣',val,blocked?'read':'','%',wrong?'请输入 0%–10% 之间的折扣。此值未保存。':''),edit?field('修订原因',D('noReason')?'':'申请将优惠调整至 10%，重新核对预算。','textbox',D('noReason')?'0 / 200':'',D('noReason')?'请填写 1–200 字的修订原因。':''):field('计价依据','PL-01　 /　 人民币','read'),note(locked?'已交付版本仅供查阅':stale?'价表已超出演示有效期':wrong?'输入不在允许范围内':D('noReason')?'修订原因不能为空':'修订将替代 V1',locked?'当前版本不能继续修订。':stale?'停止核价、送审和交付。请核对有效价表后再试。':wrong?'未产生新的金额，也不能打开正式报价预览。':'原审批决定仅留历史，新版必须重新送审。',blocked||wrong||D('noReason')?'amber':''))
 frame(hero(edit?'新建修订':trial?'折扣试算':compare?'版本记录':'方案报价',project,r.title,'','amber'),split(box('报价条件','calculator',input+foot('只对当前申请生效',actions(blocked?r.next:edit?'创建修订':'重新计算','返回报价','',wrong||D('noReason')?'disabled':'primary'))),box(locked?'版本信息':'核算结果','receipt-text',wrong||stale?empty('pause',stale?'请先核对价表':'等待有效折扣',stale?'历史价表不可用于新的报价。':'输入合规数值后，再查看税额、总额和预算差额。',''):stack(totals(+val),assist('inspect',locked?'保留批准记录':'重新送审',locked?'本次交付有固定的批准快照。':'新草稿不会自动创建审批任务。'))),'grow'));return}
 if(D('blockedBudget')){
 frame(hero('方案报价',project,'超出预算',actions('提交审批','折扣试算','send','disabled'),'red'),split(box('报价明细','receipt-text',stack(note(advice,'含税总额已超过客户预算，本次未创建审批任务。','red'),sheet(['产品与服务','数量','未税单价','含税小计'],labels.map((name,i)=>[product(i),c.lines[i].qty,money(pr.items[i].unit_price_excl_tax),money(priceLine(i,5))]),[36,14,25,25],'numeric'),metrics(['未税金额','¥ 323,000'],['税额','¥ 41,990'],['含税合计','¥ 364,990']))),box('预算校验','scale',stack(kv(['申请折扣','5%'],['客户预算','¥ 360,000.00'],['含税总额','¥ 364,990.00'],['超出金额',badge('¥ 4,990.00','red')]),assist('pause','请调整后重新核价','试算不会自动修改原稿。请确认新条件后再修订。'))+foot('不可送审',actions('折扣试算')))));return}
 const details=compare?stack(kv(['当前版本',badge('V2 草稿')],['修订原因','调整优惠至 10%'],['需求与方案','V1　 /　 V1'],['数量与依据','无变化'],['价表与知识','PL-01　 /　 K1'],['审批状态','尚未送审']),assist('inspect','旧版回复已失效','旧卡片不能批准新版本。两个岗位都需要重新决定。')):stack(field('试算折扣',String(disc),'focus','%'),sub('允许范围 0%–10%，超过 5% 需加财务审核。'),totals(disc),note(over?'试算未通过':'可创建新修订',over?'请调整折扣或还原为 8%。':'仍在客户预算以内。',over?'red':'green'))
 frame(hero(compare?'版本比较':'折扣试算',project,compare?'V2 草稿':'不修改原稿',btn('返回方案报价','','arrow-left')),split(leftPane,box(compare?'修订记录':'试算参数',compare?'history':'calculator',details+foot(over?'不可应用':compare?'须重新审批':'需本人确认',actions(over?'还原 8%':compare?'核对新版':'新建修订')))))
}

function review(){
 const tech=role==='T',fin=role==='F',job=tech?'技术':'财务',name=tech?'tech_1':'fin_1'
 const ticket='V1　·　第 1 轮', end='01-04 09:00 UTC'
 const branchReview=pn==='26',rejected=any('trackRejected','rejected'),ended=D('withdrawn'),done=D('trackDelivered'),partial=any('partial','D26')
 if(pn=='23'){
 const history=D('reviewHistory'),none=D('zero')
 frame(hero('受派待办',job+'审批<i></i>'+name,'仅本人',btn('刷新列表','','refresh-cw')),split(box('我的任务','clipboard-check',stack(tabs(['待处理','已处理'],history?1:0),none?'':sheet(['商机','版本与轮次','岗位','状态','操作'],[['三园区门禁项目'+sub('OP-001'),ticket,job,badge(history?'已同意':'待处理',history?'green':'amber'),link(history?'查看记录':'去审核')]],[29,23,11,17,20]))+(none?empty('ready','当前没有待处理任务','可在已处理列表查看本人的决定。','查看已处理'):`<div class="padTop spread">${sub('共 1 条记录')}${badge('1')}</div><div class="bottom">${note('每个岗位独立审核','只显示受派给本人的任务。处理过的任务只读，不能重复作出决定。')}</div>`)),box(history?'本人决定':'任务提示','clock-3',none?assist('pilot','待办已处理完毕','如有新的受派任务，可刷新列表查看。'):stack(kv(['商机编号','OP-001'],['审批岗位',job],['当前轮次','第 1 轮'],[history?'处理时间':'演示截止',history?'01-02 10:20 UTC':end],['状态',badge(history?'已同意':'待人工决定',history?'green':'amber')]),history?note('本人已同意','决定已记录。此处仅供本人回看。','green'):assist('inspect','打开详情后核对',tech?'按园区确认容量和选型证据。':'核对价格依据、税费和折扣。'))+(!none?foot('合成时间',link(history?'查看只读记录':'打开详情')):''))));return}
 if(any('rejected','partial')){
 const decision=rejected?'财务已驳回':'等待财务决定'
 const log=trace(['ok','销售提交报价 V1','01-02 09:00　·　技术与财务任务同时创建'],['ok','技术已同意','01-02 10:20　·　本轮技术决定已记录'],[rejected?'warn':'',decision,rejected?'01-02 11:35　·　需调整折扣':'演示截止 01-04 09:00 UTC'],['off',rejected?'交付已阻断':'尚未生成交付包',rejected?'创建修订并重新审批后才可申请。':'全部必审岗位同意后由销售申请。'])
 const later=rejected?'调整折扣后重新核算预算。新版本不会继承本轮决定。':'不需要重新提交。财务审核结束后，请在这里查看结果。'
 frame(hero('审批记录',quote,rejected?'已驳回':'审批中',actions(rejected?'新建修订':'查看项目进度','','arrow-right'),rejected?'red':'amber'),split(box('第 1 轮 · 处理时间线','history',stack(note(decision,later,rejected?'red':'amber'),log)+foot('时间均为合成样例，按 UTC 展示。',link('打开报价')),badge('V1')),box('当前报价','receipt-text',stack(totals(8),rejected?note('驳回原因','需调整折扣','red'):assist('pilot','还差财务岗位','技术决定只在当前轮次有效。'))+foot('仅本人项目',link('版本记录')))))
 return
 }
 if(branchReview){
 const heading=tech?'技术审批进度':fin?'财务审批进度':'项目进度'
 const routeState=done?'待取件':ended?'已撤销':rejected?'财务驳回':tech||fin?'本人待审':'审批中'
 const isMine=tech||fin
 const act=done?'查看文件':rejected?'新建修订':isMine?'打开受派任务':ended?'查看历史':'查看审批记录'
 const detail=done?'正式交付包已经生成，取件前再次核验身份。':ended?'撤销后的历史记录仅供查看，不能继续审批或交付。':rejected?'本轮已结束。需修订并重新送审，不能沿用原决定。':partial?'技术已同意。财务仍待处理，全员通过后由销售申请交付。':isMine?'只可处理本轮分派给本人的任务。其他岗位的决定不在此处展示。':'技术与财务并行处理，无需等待另一岗位先审批。'
 const node=(x,y,icon,title,desc,n,k=false)=>`<div class="node ${k?'chosen':''}" style="left:${x}px;top:${y}px">${square(icon,n)}${block(title,desc)}</div>`
 const line=`<svg viewBox="0 0 855 466" preserveAspectRatio="none"><defs><marker id="arr" markerWidth="7" markerHeight="7" refX="6" refY="3.5" orient="auto"><path d="M0 0L7 3.5 0 7Z" fill="#679df8"/></marker></defs><g fill="none" stroke="#79a9f7" stroke-width="2.3" marker-end="url(#arr)"><path d="M257 229H288V110H307"/><path d="M257 229H288V343H307"/><path d="M545 110H566V229H593"/><path d="M545 343H566V229H593"/></g>${rejected?'<path d="M428 395V432H138V285" fill="none" stroke="#d47343" stroke-dasharray="6 5" stroke-width="2.5"/><text x="206" y="422" font-size="14" fill="#ae4b1a">退回销售修订</text>':''}</svg>`
 const diagram=`<div class="diagram" style="height:466px;width:855px;margin:auto">${line}${node(20,178,'receipt-text','销售提交','报价 V1 · 第 1 轮',0,rejected)}${node(307,59,'boxes','技术审核',isMine&&!tech?'独立任务':ended?'已关闭':tech||D('pending')?'待处理':'已同意',1,tech||D('pending'))}${node(307,292,'coins','财务审核',isMine&&!fin?'独立任务':done?'已同意':ended?'已关闭':rejected?'驳回 · 需调整折扣':'待处理',3,fin||!isMine&&!done&&!rejected&&!ended)}${node(593,178,'package-check','销售交付',done?'已生成 · 可取件':rejected||ended?'已阻断':'等待全员通过',2,done)}</div>`
 const status=tech?'核对设备数量与依据':fin?'核对价格与税费':done?'交付文件已就绪':rejected?'需调整折扣':ended?'本轮已撤销':partial?'等待财务处理':'等待两个岗位处理'
 const topData=kv(['报价版本','V1'],['审批轮次','第 1 轮'],['当前状态',badge(routeState,rejected?'red':done?'green':'amber')],[isMine?'受派人':done?'交付包':'提交人',isMine?name:done?'1 份 · 4 个文件':'林知远'])
 const extra=done?assist('deliver','申请已完成','逐项取件，不会自动外发。'):rejected?note('驳回原因','需调整折扣。修订后重新送审。','red'):isMine?note('待本人处理','演示截止　'+end,'amber'):assist('pilot','交付条件','两个岗位都同意后，再核对报价和价表是否仍在有效期内。')
 frame(hero(heading,quote,routeState,actions(act,'','arrow-right'),rejected?'red':done?'green':'amber'),split(box('项目流程','route',stack(diagram,note(status,detail,rejected?'amber':done?'green':''))+foot(ended?'撤销属于后续演练场景。':'每轮审批只对当前版本有效。',badge('第 1 轮')),link(isMine?'我的待办':'版本记录')),box('当前环节','clipboard-check',stack(topData,extra)+foot(done?'取件前重新验权':isMine?'仅处理本人任务':'仅本人商机',link(act))),'branch grow'));return}
 const old=any('duplicateDecision','closed','hash','superseded','roundExpired','decisionUnknown','self')
 const taskTitle=job+'审批'
 const common=hero(taskTitle,quote,old?'暂停操作':'本人受派',btn('返回待办','','arrow-left'),old?'amber':'')
 const reasonField=(bad)=>field('驳回理由（必填）',bad?'':'需调整折扣','textbox '+(bad?'invalid':'focus'),bad?'0 / 100':'5 / 100',bad?'理由去除空白后应为 1–100 字。':'')
 const confirm=D('acceptForm')?veil('确认同意技术方案？',stack(kv(['商机','三园区门禁项目'],['版本与轮次',ticket],['核对摘要','421cf87c…'],['岗位','技术 · tech_1']),note('此决定仅代表技术岗位','提交后不可重复决定，仍需其他必审岗位独立处理。')),'确认同意','再核对'):any('rejectForm','reasonRequired')?veil('驳回本轮报价',stack(note('本轮审批将结束','销售需根据理由重新修订后送审。','amber'),reasonField(D('reasonRequired'))),'确认驳回','返回核对',D('reasonRequired')?'disabled':'danger'):''
 const state={duplicateDecision:'本人已同意，重复请求未增加决定。',closed:'本轮已有有效驳回。未处理任务已关闭，无法再作决定。',hash:'当前摘要与打开任务时不一致。请回到本人待办重新读取。',superseded:'报价 V1 已被新版本替代。旧任务的回复不会用于新版本。',roundExpired:'已到演示截止时间，原任务已关闭，报价已退回提交人。',decisionUnknown:'提交后连接中断。请先查询原任务，在结果明确前不要重复提交。',self:'提交人与审批人必须不同。请联系成员管理员检查岗位配置。'}
 if(old){
 frame(common,split(box('任务状态','clipboard-check',empty(D('duplicateDecision')?'ready':'pause',r.title,state[id],r.next)),box('本次审批','history',stack(kv(['任务岗位',job],['受派人',name],['报价版本','V1'],['审批轮次','第 1 轮'],['演示截止',end]),note(D('decisionUnknown')?'结果尚未确认':'本次未新增决定',r.recovery+'。','amber'))+foot('当前不可提交',btn('同意','disabled')))));return}
 const techBody=stack(metrics(['门禁读头','240<em>个</em>'],['控制器','12<em>台</em>'],['单台容量','20<em>个</em>']),siteInfo(),slab('<h3>门禁读头　→　控制器　→　统一管理平台</h3>'+sub('按园区分别向上取整。统一管理平台 1 套，安装调试 1 项。')),row(badge('K1　·　已授权','green'),link('D1@2　第 4 页第 2 段'),link('D2@1　第 2 页第 3 段')))
 const finBody=stack(metrics(['含税总额','¥ 353,464'],['含税预算','¥ 360,000'],['预算余额','¥ 6,536']),quoteGrid(),note('优惠 8% · 需财务审批','允许优惠 0%–10%，超过 5% 追加财务。模拟税率 13%，价表 PL-01。'))
 const reviewMeta=kv(['本次岗位',job+'　·　'+name],['核对摘要','421cf87c…'],['报价版本','V1'],['审批轮次','第 1 轮'],['演示截止',end],['状态',badge('待本人决定','amber')])
 frame(common,split(box(tech?'技术配置核对':'价格与税费核对',tech?'boxes':'coins',(tech?techBody:finBody)+foot(tech?'方案 V1　 /　 需求 V1':'折后未税 ¥ 312,800.00　 /　 税额 ¥ 40,664.00',badge(tech?'数量与选型':'财务只读'))),box('我的决定','clipboard-check',stack(reviewMeta,note('请本人核对后决定','驳回时需写明理由。提交前将重新核对版本、摘要和本轮截止时间。'),sub('演示规则与时间仅用于合成样例。'))+foot('一次有效决定',row(btn('驳回','red'),btn('同意','primary','check')))),'wide grow'),confirm)
}
function recovery(){
 const record={
 unauthorized:['401','当前身份已失效','请从可信入口重新验证身份，验证通过后再打开工作区。'],
 forbidden:['403','当前身份无法继续操作','成员状态或岗位已变化。请联系所在企业的成员管理员。'],
 csrf:['403','此表单已失效','请重新打开表单，核对输入后再提交。本次操作没有生效。'],
 notFound:['404','无法查看此内容','链接可能已失效，或当前身份无法查看。请从可用入口重新进入。'],
 httpError:['405','此入口暂不可用','无法通过当前方式打开页面。请从工作区重新选择操作。'],
 service:['503','暂时无法读取最新状态','依赖服务暂时不可用。请稍后查询原记录，再决定是否继续。'],
 internal:['500','暂时无法确认结果','请先确认原操作的状态。如需协助，请提供追踪编号 AT-025。'],
 D25:['412','报价已在其他窗口更新','当前操作未覆盖最新内容。请重新读取最新报价，再核对差异。'],
 conflict:['409','V1 已被 V2 替代','旧版本只供回看，不能继续送审或交付。请以当前草稿为准。'],
 pastDue:['409','报价已过演示有效期','原版本不再允许提交、生成文件或取件。请先检查是否可以新建修订。']
 }
 const [code,t,tip]=record[id]
 frame(hero('访问与恢复','工作区<i></i>操作反馈','',btn('返回入口','','arrow-left')),box('操作未完成','circle-alert',`<div class="empty">${art(D('notFound')?'search':'pause',216)}${badge('状态 '+code,'amber')}<div class="title">${t}</div><p>${tip}</p><div style="margin-top:16px">${actions(r.next,'','arrow-right')}</div></div>`+foot('合成演示',sub(r.recovery))))
}

