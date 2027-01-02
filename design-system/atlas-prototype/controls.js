const picker=find('picker')
function popup(title,html,ok,callback,wide=false){
 const prior=document.activeElement
 picker.className=wide?'wide':''
 picker.innerHTML=`<div class="cap spread"><h2>${esc(title)}</h2><button aria-label="关闭" class="closeMe">×</button></div><div class="content">${html}<div class="noteerr" role="alert"></div>${ok?'<div class="row decide">'+btn('取消')+btn(ok,'primary')+'</div>':''}</div>`
 picker.setAttribute('aria-label',title)
 picker.querySelector('.closeMe').onclick=()=>picker.close()
 if(ok){
 picker.querySelector('.decide button').onclick=()=>picker.close()
 const action=picker.querySelector('.decide .primary')
 action.onclick=()=>{if(callback?.()!==false&&action.isConnected)picker.close()}
 }
 if(!picker.open){picker.showModal();picker.onclose=()=>{if(prior?.isConnected)prior.focus({preventScroll:true})}}
 picker.scrollTop=0
 ;(picker.querySelector('input,textarea,select')||picker.querySelector('.closeMe')).focus({preventScroll:true})
}
picker.addEventListener('click',e=>{if(e.target===picker){const rect=picker.getBoundingClientRect();if(e.clientX<rect.left||e.clientX>rect.right||e.clientY<rect.top||e.clientY>rect.bottom)picker.close()}})
function choice(title,entries,lead=''){
 popup(title,lead+'<div class="choices">'+entries.map(([t,s])=>'<button><b>'+esc(t)+'</b><span>'+esc(s)+'</span></button>').join('')+'</div>',null,null,true)
 all('.choices button',picker).forEach((b,i)=>b.onclick=()=>{picker.close();entries[i][2]()})
}
function switchRole(){
 choice('切换演示岗位',[
 ['销售 · 林知远','管理本人商机、核价与取件',()=>go('D08')],
 ...['T','F'].map(k=>[roleName[k],activeTask(k)?'1 个任务待处理':db().decisions[k]?'查看本人已处理记录':'当前没有受派任务',()=>go(db().decisions[k]?'reviewHistory':inbox(k),k)]),
 ['产品经理','提出变更并预览依赖影响',()=>go('D14')],
 ['知识管理员','独立审核、发布与回退',()=>go(liveKnowledge.home('K'))],
 ['脱敏回放','查看调用记录和回归评测',()=>go('D15')]],'<div class="story">'+art('pilot',90)+'<div><h3>每个岗位独立操作</h3>'+sub('这里模拟多个账号接手同一笔业务。切换岗位不会代替人工决定。')+'</div></div>')
}
function routes(){
 choice('流程导航',[
 ['01　新建商机','从客户原话开始，保留已有商机',()=>go('D17')],
 ['02　识别与关联','选择已有商机，核对提取字段',()=>go('D09')],
 ['03　确认需求','分园区数量、含税预算和折扣',()=>go('D03')],
 ['04　部署与依据','容量核算、发布版本和证据',()=>go('D12')],
 ['05　核价与修订','试算折扣、核对报价、提交审批',()=>go('D04')],
 ['06　审批与进度','在进度页切换到待办岗位',()=>go('D26')],
 ['07　交付与取件','全审后由销售申请生成文件',()=>go('D07')],
 ['08　知识变更','切换产品经理，预览、审核、发布与回退',()=>go('D14')],
 ['09　协作回放','暂停、人工接管与断点恢复',()=>go('D10')],
 ['10　运行与评测','查找脱敏记录，复核失败样例',()=>go('D15')]
 ],'<div class="story">'+art('greet',90)+'<div><h3>从建档开始，或接着处理样例报价</h3>'+sub('跟随顶栏右侧的操作继续。选择「异常演练」可独立体验失败与恢复，随时回到当前进度。')+'</div></div>')
}
function openLab(){
 const groups=[...new Set(catalog.map(x=>x.group))]
 popup('异常与场景演练',`<div class="filters"><input id="labQuery" aria-label="搜索场景" placeholder="查找超预算、过期、驳回、断线…"><select id="labGroup" aria-label="按业务筛选"><option value="">全部业务</option>${groups.map(g=>'<option>'+g+'</option>').join('')}</select><select id="labPage" aria-label="按页面筛选"><option value="">全部页面</option>${catalog.slice(0,26).map(x=>'<option value="'+x.page+'">'+x.page+' '+x.title+'</option>').join('')}</select></div><div class="statusText"></div><div class="listArea"></div>`,null,null,true)
 function filterLab(){
 const qText=$('#labQuery').value.toLowerCase().trim(),group=$('#labGroup').value,pg=$('#labPage').value
 const list=[...catalog.slice(26),...catalog.slice(0,26)].filter(s=>(!group||group===s.group)&&(!pg||pg===s.page)&&Object.values(s).join(' ').toLowerCase().includes(qText))
 $('#picker .statusText').textContent=list.length+' 个独立场景　·　点击开始演练，主流程进度保持不变。'
 const area=$('#picker .listArea')
 area.innerHTML=list.map(s=>`<button class="option" data-id="${s.id}"><small>${s.page}　${s.group}　/　${s.role}</small><b>${s.title}</b><span>${s.trigger}　→　${s.summary}</span></button>`).join('')||sub('未找到场景，请换个关键词。')
 area.scrollTop=0
 }
 all('input,select',picker).forEach(e=>e.oninput=filterLab)
 $('#picker .listArea').onclick=e=>{const el=e.target.closest('[data-id]');if(el)seed(el.dataset.id)}
 $('#labQuery').onkeydown=e=>{if(e.key==='Enter')$('#picker .option')?.click()}
 filterLab()
}
function projectSearch(){
 popup('查找本人的商机与报价','<input aria-label="搜索商机" id="projectSearch" placeholder="输入商机名称、客户编号或报价版本"><div class="listArea"></div>',null,null,true)
 const input=$('#projectSearch')
 input.oninput=()=>{
 const list=work.projects.filter(d=>[d.title,d.code,d.customer,'V'+d.v].join(' ').toLowerCase().includes(input.value.trim().toLowerCase()))
 $('.listArea').innerHTML=list.map(d=>`<button class="option"><b>${esc(d.title)}</b><span>${esc(d.customer)} · ${esc(d.code)} · ${statusName[d.status]}</span></button>`).join('')||sub('没有符合条件的商机')
 all('#picker .option').forEach((b,i)=>b.onclick=()=>{select(list[i].code);go('D02')})
 }
 input.oninput();input.onkeydown=e=>{if(e.key==='Enter')$('#picker .option')?.click()}
}
function renderTools(){
 const label=lab?'独立演练':'主流程'
 const [s,k]=nextAction()
 const action=['T','F'].includes(role)&&D('reviewHistory')&&db().status==='review'?['切换至'+roleName[pendingRole()]+'待办',inbox(pendingRole())]:[s,k]
 if(['generationFailed','uncertain','creating','expired','obsolete','waiting','rejectDelivery','revoked','filePrice','deniedFile'].includes(id)){action[0]='查看步骤';action[1]='help'}
 if(action[1]===id||(['T','F'].includes(role)&&pn==='06'&&!D('reviewHistory'))){
 action[0]=D('D04')&&db().status==='draft'?'核对送审':'查看步骤'
 action[1]=action[0]==='核对送审'?'submitForm':'help'
 }
 if(id==='D07'){action[0]='申请交付';action[1]='deliveryForm'}
 if(id==='D12'&&db().status==='confirmed'){action[0]='申请报价';action[1]='apply'}
 if(['D17','D11','D03'].includes(id)&&$('.hero .primary,.paper .primary')){action[0]='继续当前步骤';action[1]='primary'}
 if($('body>.scrim')){action[0]='返回核对';action[1]='cancel'}
 const tool=(key,title,cls='')=>`<button class="${cls}" data-tool="${key}">${esc(title)}</button>`
 find('pilotBar').innerHTML=`<b>ATLAS</b><span class="dull">交互原型</span><span class="sepbar"></span>${tool('flow','流程导航')}${tool('lab','异常演练')}${failures().length?tool('fail',work.once?'已设置异常':'模拟故障',work.once?'lab':''):''}${tool('role',roleName[role]+'　⌄')}${tool('back','上一步')}${tool('reset','重置')}<span class="sepbar"></span><span class="dull">${esc(label)}　/　${esc(r.title)}</span><div class="grow"></div>${lab?tool('resume','结束演练 · 返回主流程','lab'):''}${tool('next',action[0]+'　→','continue')}`
 find('pilotBar').onclick=e=>{
 const t=e.target.closest('button')?.dataset.tool
 if(t==='flow')routes()
 if(t==='role')switchRole()
 if(t==='lab')openLab()
 if(t==='fail')armFailure()
 if(t==='resume')leaveLab()
 if(t==='reset')popup('重置'+(lab?'当前演练':'主流程')+'？',sub(lab?'恢复到该场景的起点，主流程不会变化。':'恢复初始样例，本次浏览器会话内的新建商机与决定会清除。'),'确认重置',()=>{if(lab)seed(lab);else{storeMain=work=fresh();paintScene()}})
 if(t==='back')backStep()
 if(t==='next'){if(action[1]==='help')routes();else if(action[1]==='cancel')$('.dialog .footer button')?.click();else if(['primary','apply'].includes(action[1])){const btn=$('.hero .primary,.paper .primary');if(btn?.disabled)msg('请先修正标出的字段');else btn?.click()}else go(action[1])}
 }
}
function backStep(){
 let prev
 while((prev=work.back.pop())){
 const [k,w]=prev
 if(!sceneTable.has(k)||k===id||['acceptForm','rejectForm','reasonRequired','submitForm','deliveryForm','creating','kbPending','kbBuild','kbRollback','reviseForm'].includes(k))continue
 if(['T','F'].includes(w)&&!activeTask(w)&&k!=='reviewHistory'){go(db().decisions[w]?'reviewHistory':'zero',w,false);return}
 if(['D07','D24'].includes(sceneTable.get(k).page)){go('D07','S',false);return}
 go(k,w,false);return
 }
 if(lab)leaveLab();else go('D08','S',false)
}
const activeSelector='button,nav .row,aside a,.collapse,.brand,.person,.tools>.ic,.search,.a-link,.link,.step,.tablist span,.details .field,.dialog>.spread>svg,[data-jump]'
function bindControls(){
 const modal=$('body>.scrim')
 $('main').inert=!!modal;$('#top').inert=!!modal
 all(activeSelector).forEach(el=>{
 if(el.closest('#picker,#pilotBar'))return
 el.dataset.act='1'
 if(el.tagName!=='BUTTON'){el.tabIndex=0;el.setAttribute('role','button');el.setAttribute('aria-label',el.textContent.trim()||(el.closest('.dialog')?'关闭':'打开流程导航'))}
 })
 if(modal){modal.setAttribute('role','dialog');modal.setAttribute('aria-modal','true');modal.querySelector('textarea,input,button')?.focus({preventScroll:true})}
}
function dispatch(el){
 const t=el.textContent.trim()
 if(el.matches('.collapse')){compact=!compact;$('main').classList.toggle('fold',compact);el.lastChild.textContent=compact?'展开菜单':'收起菜单';return}
 if(el.matches('.search'))return projectSearch()
 if(el.matches('.person'))return switchRole()
 if(el.matches('.tools>.ic'))return routes()
 if(el.matches('.brand'))return role==='S'?go('D08'):switchRole()
 if(el.matches('.dialog>.spread>svg'))return $('.dialog .footer button')?.click()
 if(el.dataset.jump)return go(el.dataset.jump)
 if(el.closest('nav,aside')){
 if(['P','K','X'].includes(role)&&liveKnowledge.click(t,el))return
 return businessClick(t,el)
 }
 if(t==='确认送审'&&fire('confirm')||t==='确认申请'&&fire('generate')||['预览','下载'].includes(t)&&fire('file'))return
 if(t==='审批记录'&&role==='S')return reviewLog()
 if(subFlow()?.click(t,el))return
 businessClick(t,el)
}
document.addEventListener('click',e=>{
 if(e.target.closest('#picker,#pilotBar,input,textarea,select'))return
 const el=e.target.closest('[data-act]')
 if(el&&!el.disabled&&el.isConnected)dispatch(el)
})
document.addEventListener('keydown',e=>{
 if(picker.open)return
 if(e.key==='Escape'&&$('.scrim')){e.preventDefault();$('.dialog .footer button')?.click();return}
 if(e.target.closest('input,textarea,select'))return
 if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'&&role==='S'){e.preventDefault();projectSearch()}
 if(['Enter',' '].includes(e.key)&&e.target.matches('[role="button"]')){e.preventDefault();e.target.dispatchEvent(new MouseEvent('click',{bubbles:true}))}
})
function resizeStage(){document.body.style.zoom=Math.max(.64,Math.min(innerWidth/1600,innerHeight/1052));document.body.style.margin='0 auto'}
window.addEventListener('resize',resizeStage)
resizeStage()
if(sceneTable.has(location.hash.slice(1)))seed(location.hash.slice(1));else paintScene()
window.addEventListener('hashchange',()=>sceneTable.has(location.hash.slice(1))?seed(location.hash.slice(1)):leaveLab())


// Arm a one-shot failure. Only an explicit action forks the local session.
function failures(){
 const d=db()
 if(['D04','submitForm'].includes(id)&&d.status==='draft'&&calc().total<=d.budget)
 return [['confirm','noReviewer','确认送审时没有合格审批人'],['confirm','pastDue','确认送审时报价过期']]
 if(['D06','finance'].includes(id)&&activeTask(role))
 return [['decision','decisionUnknown','提交决定后连接中断'],['decision','roundExpired','提交时审批轮次过期']]
 if(['D07','deliveryForm'].includes(id)&&d.status==='approved')
 return [['generate','generationFailed','确认申请后生成失败'],['generate','uncertain','申请提交后结果未知']]
 if(id==='D24'&&d.status==='delivered')return [['file','deniedFile','打开文件时访问权限被收回'],['file','filePrice','打开文件时价表过期']]
 return []
}
function armFailure(){
 const options=failures()
 choice('模拟下一次操作异常',options.map(([event,code,label])=>[label,sceneTable.get(code).recovery,()=>{
 work.once={event,code,project:db().code,v:db().v,who:role}
 renderTools();msg('已设置。请继续操作，异常将出现在独立演练中。')
 }]).concat([['保持正常流程','取消未触发的异常',()=>{delete work.once;renderTools()}]]),sub('触发后会保留当前进度，可随时结束演练并回到操作前。'))
}
function fire(event){
 const x=work.once
 if(!x||x.event!==event||db().code!==x.project||db().v!==x.v||role!==x.who)return false
 delete work.once
 const code=x.code
 if(!lab){
 save();work=structuredClone(storeMain);lab=code
 }
 const d=db()
 if(['pastDue','roundExpired'].includes(code))d.status='expired'
 if(event==='generate')liveDelivery.record(code)
 if(event==='file')d.delivery.blocked=code
 go(code,event==='decision'?role:undefined)
 return true
}

