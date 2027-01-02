'use strict';
// D26 uses the same in-memory ledger as the workspace and the task list.
const progressView={focus:'',zoom:1,x:0,y:0,edge:'',filter:false,paused:false};
const boardSize={w:940,h:616};
// Keep the original three lanes. Only the two assigned roles share a column.
const progressSteps=[
 ['register','商机建档',16,54,'销售负责人','登记客户、商机和负责人，保存含税预算。'],
 ['confirm','需求确认',257,54,'销售负责人','核对每个园区的读头数、服务范围和优惠申请。缺项可先保存草稿。'],
 ['plan','部署方案',498,54,'销售负责人','按园区生成配置清单。逐行核对数量、服务和选型依据，资料变更后重新核验。'],
 ['price','报价试算',739,54,'销售负责人','按行试算优惠并核对预算。修订会生成新版本，必须重新送审。'],
 ['submit','提交审批',739,278,'销售负责人','核对当前版本和受派岗位，确认后创建本轮任务。'],
 ['tech','技术审核',377,219,'技术审核','检查园区容量、设备配置和选型证据，再由受派技术人员本人决定。'],
 ['fin','财务审核',377,337,'财务审核','核对优惠、税额和预算，再由受派财务人员本人决定。'],
 ['resolve','审批结果',16,278,'系统汇总','全部必审岗位同意后通过。驳回或过期会关闭本轮审批。'],
 ['apply','申请交付',16,508,'销售负责人','由商机负责人申请交付已获批准的当前版本。'],
 ['pack','生成文件',377,508,'系统生成','按同一批准版本生成报价单、部署方案、引用清单和文件清单。'],
 ['download','预览下载',739,508,'销售负责人','每次取件重新核对身份和版本。文件由负责人保存，不会自动发送。']
];
const routes=[
 ['register','confirm','M202 94H254','建档后核对本单需求。'],
 ['confirm','plan','M443 94H495','必要字段齐全并经销售确认，才可生成方案。'],
 ['plan','price','M684 94H736','全部方案行核验通过，才可创建报价。'],
 ['price','submit','M875 134V275','核价通过、价表有效且岗位配置齐全，才可送审。'],
 ['submit','tech','M739 318H687Q670 318 670 301V276Q670 259 653 259H566','每笔送审均需技术审核。'],
 ['submit','fin','M739 318H687Q670 318 670 335V360Q670 377 653 377H566','按当前报价的审批规则决定是否需要财务审核。'],
 ['tech','resolve','M377 259H307Q290 259 290 276V301Q290 318 273 318H205','技术决定计入本轮审批结果。'],
 ['fin','resolve','M377 377H307Q290 377 290 360V335Q290 318 273 318H205','需要双审时，两位受派人可按任意顺序处理。'],
 ['resolve','price','M109 278V191Q109 174 126 174H770Q787 174 787 157V137','驳回或过期后，销售修订报价。新版本不会继承原审批。','退回修订',456,174],
 ['resolve','apply','M109 358V505','全部必审岗位通过，本轮仍有效，负责人可申请交付。','审批通过',109,410],
 ['apply','pack','M202 548H374','生成中断时先查原请求，避免重复申请。'],
 ['pack','download','M563 548H736','生成成功后仅负责人可预览和下载当前版本。']
];
const progressAccess=()=>sales()||assigned();
const progressOptions=()=>Array.from(ledgers.values()).filter(d=>sales()||assigned(d));
function prepareProgress(){
 const key=[s.id,s.role,s.rev,s.status,s.confirmed,s.planned,s.quote,s.stale,s.guard,s.retry,s.checked.join(),s.yes.join(),s.revoked,s.downloaded].join('/');
 if(progressView.key!==key)Object.assign(progressView,{key,focus:'',edge:'',zoom:1,x:0,y:0,filter:false})
}
function progressModel(){
 const access=progressAccess(),owner=sales(),audit=reviewer(),dual=!access||roleIds().length===2;
 const entries={},blocked=['已过期','已驳回'].includes(s.status),pending=s.status==='待审批',
 approved=['已批准','已交付'].includes(s.status),done=s.status==='已交付';
 for(const [key,title,x,y,role,desc] of progressSteps){
  entries[key]={key,title,x,y,role,desc,style:'later',label:access?'未开始':role}
 }
 const set=(key,style,label)=>Object.assign(entries[key],{style,label});
 const complete=(k,t='已完成')=>set(k,'passed',t);
 const active=(k,t='待处理')=>set(k,'live',t);
 const blockedAt=(k,t)=>set(k,'hold',t);
 const pick=()=>Object.values(entries).find(t=>['hold','live'].includes(t.style))?.key;
 if(!access)return {entries,current:'register',summary:reviewer()?'暂无本轮受派任务':'流程说明',access,dual};
 const c=owner?calc():null;
 complete('register','已建档');
 if(s.confirmed)complete('confirm','已确认');else active('confirm',s.record?.rev?'待补充':'待确认');
 if(s.confirmed){
  if(!s.planned)active('plan','待生成');
  else if(s.stale)blockedAt('plan','依据失效');
  else if(!ready(s))active('plan',`已核对 ${parts().filter(i=>s.checked[i]).length} / ${parts().length}`);
  else if(!s.quote)active('plan','待生成报价');
  else complete('plan','已核验')
 }
 if(!dual&&s.quote&&ready(s))set('fin','skip','无需财务审核');
 if(s.quote&&ready()){
  complete('price','报价 V'+s.rev);
  if(s.round)complete('submit',`第 ${s.round} 轮`);
  else if(s.guard)blockedAt('submit',s.guard==='price'?'价表失效':'受派人缺失');
  else if(c?.room<0)blockedAt('price','超出预算');
  else active('submit','待销售送审');
 }
 if(s.round){
  for(const r of roleIds()){
   const k=r==='tech_1'?'tech':'fin';
   if(audit&&r!==s.role)set(k,'other','同轮岗位');
   else if(s.yes.includes(r))complete(k,'已同意');
   else if(s.rejectedBy===r)set(k,'closed','已驳回');
   else if(pending)active(k,audit?'待我审核':'待处理');
   else set(k,'later','本轮已关闭')
  }
  if(approved)complete('resolve','已通过');
  if(blocked){
   set('resolve','closed',s.status);
   blockedAt('price','待销售修订')
  }
  if(pending)set('resolve',audit&&s.yes.includes(s.role)?'live':'later',owner?`已同意 ${s.yes.length} / ${roleIds().length}`:'等待本轮结束');
 }
 if(approved){
  if(done||owner&&s.retry)complete('apply','已申请');else active('apply','待销售申请');
  if(done){
   complete('pack',owner?'已生成 4 份':'已交付');
   if(audit)set('download','other','仅销售可见');
   else if(s.revoked)blockedAt('download','权限已撤销');
   else if(s.downloaded)complete('download','已发起下载');
   else active('download','可取件')
  }else if(owner&&s.retry)blockedAt('pack',s.retry==='failed'?'生成失败':'结果待查')
 }
 const current=blocked?'price':audit&&pending&&!s.yes.includes(s.role)?(s.role==='tech_1'?'tech':'fin'):pick()||(owner?'download':'pack');
 const summary=blocked?s.status+'，待销售修订':pending&&owner?s.yes.length?'等待'+roleIds().filter(r=>!s.yes.includes(r)).map(r=>roles[r]).join('、'):dual?'等待技术与财务审核':'等待技术审核':
  pending&&audit?s.yes.includes(s.role)?'本人已同意，等待本轮结束':'待我审核':done&&audit?'已交付':entries[current].label;
 return {entries,current,summary,access,dual}
}
function progressTarget(t,m){
 if(!m.access)return reviewer()?jump(23,'查看受派任务'):btn('切换演示身份','roles','users');
 const key=t.key;
 if(reviewer()){
  if(key===(s.role==='tech_1'?'tech':'fin'))return jump(6,s.status==='待审批'&&!s.yes.includes(s.role)?'核对并决定':'查看本人任务','primary');
  return jump(23,'查看受派记录')
 }
 if(key==='register')return jump(2,'查看商机');
 if(key==='confirm')return jump(s.record?19:3,'核对需求','primary');
 if(key==='plan'&&s.confirmed&&!s.planned)return action('生成部署方案','plan','boxes');
 if(key==='plan'&&s.planned)return jump(12,s.stale?'恢复资料并核验':ready()&&!s.quote?'前往生成报价':'核验方案','primary');
 if(key==='price'&&ready(s)&&!s.quote)return jump(12,'前往生成报价','primary');
 if(key==='price'&&calc())return jump(13,'试算与修订','primary')+jump(4,'核对报价');
 if(key==='submit'&&calc())return jump(4,s.round?'查看报价':'核对报价并送审','primary');
 if(['tech','fin'].includes(key)&&s.round){
  const who=key==='tech'?'tech_1':'fin_1';
  return t.style==='live'?action('切换至'+roles[who],'progress-take-'+who,'users')+jump(6,'查看审批进度'):jump(6,'查看审批进度')
 }
 if(key==='resolve'&&s.round)return ['已驳回','已过期'].includes(s.status)?jump(13,'修订并重新试算','primary'):jump(6,'查看审批进度');
 if(['apply','pack','download'].includes(key)&&['已批准','已交付'].includes(s.status)){
  return key==='download'&&taskCanReadFiles()?jump(24,'预览与下载','primary'):jump(7,'进入交付中心','primary')
 }
 return jump(nextPage(),'继续当前步骤','primary')
}
function progressDetail(m){
 const view=progressView,t=m.entries[view.focus||m.current],e=routes[view.edge];
 const owner=sales(),visible=m.access;
 const noteText=e?e[3]:stageDescription(m,t);
 const heading=e?m.entries[e[0]].title+' → '+m.entries[e[1]].title:t.title;
 const details=view.focus&&!e?stageFacts(m,t):'';
 const lane=visible&&s.round?roleIds().filter(r=>owner||r===s.role).map(r=>{
  const step=m.entries[r==='tech_1'?'tech':'fin'];
  return `<button type="button" class="trace-item" data-act="progress-node-${step.key}"><span>${roles[r]}</span><b class="state-${step.style}">${step.label}</b>${ico('chevron-right')}</button>`
 }).join(''):'';
 const past=visible&&owner?s.history.slice().reverse().map(h=>line('V'+h.rev+' · '+h.disc+'%',h.review?.status||'已修订')).join(''):'';
 return `<div class="trace-body">
 <div class="trace-section stack"><div class="between"><small>${e?'流转条件':t.key==='fin'||t.key==='tech'?'人工审批':t.role}</small>${badge(t.label,t.style==='passed'?'good':['hold','closed'].includes(t.style)?'warn':'')}</div>
 <h2>${heading}</h2><p>${esc(noteText)}</p>${details}<div class="trace-buttons">${progressTarget(t,m)}</div></div>
 ${lane?`<div class="trace-section"><div class="between"><h3>${owner?'审批进度':'本人审批'}</h3><small>V${s.rev} / 第 ${s.round} 轮</small></div>${lane}<p class="trace-hint">${s.status==='待审批'?m.dual?'两个岗位可按任意顺序审批。':'本轮只需技术审核。':s.status==='已交付'?'本轮已通过。':'本轮'+s.status+'。'}</p></div>`:''}
 ${past?`<div class="trace-section stack"><h3>历史版本</h3>${past}${jump(5,'比较版本')}</div>`:''}
 </div>`
}
// Build short rows from the same role projection used by the inspector.
// Unassigned viewers receive a diagram of the process with no deal fields.
function progressRows(m){
 const e=m.entries,owner=sales(),tech=owner||s.role==='tech_1',finance=owner||s.role==='fin_1';
 const common={
  register:['客户与项目登记',['客户归属','销售'],['项目名称','建档'],['负责人','确认']],
  confirm:['核对业务需求',['需求明细','补充'],['服务范围','核对'],['需求版本','确认']],
  plan:['生成部署方案',['设备清单','配置'],['服务清单','配置'],['方案版本','生成']],
  price:['编制报价草稿',['计价规则','核对'],['版本差异','对比'],['报价草稿','确认']],
  submit:['发起人工审批',['报价版本','确认'],['审批岗位','分派'],['任务轮次','创建']],
  tech:['技术岗位核对',['设备配置','审核'],['依赖关系','审核'],['选型依据','审核']],
  fin:['财务岗位核对',['价格明细','审核'],['优惠条件','审核'],['核价结果','审核']],
  resolve:['汇总本轮决定',['必审岗位','汇总'],['轮次状态','核对'],['处理结果','反馈']],
  apply:['销售发起交付',['当前版本','核对'],['生效状态','核对'],['交付申请','确认']],
  pack:['生成四份交付件',['报价单','HTML'],['部署方案','HTML'],['引用与清单','CSV / JSON']],
  download:['销售授权取件',['取件权限','重查'],['文件预览','逐件'],['保存文件','本机']]
 };
 if(!m.access)return common;
 const confirmed=s.confirmed,planned=confirmed&&s.planned,verified=ready(s),quoted=verified&&s.quote;
 const c=finance&&quoted?calc():null,q=confirmed&&tech?qtyFor(s):null;
 const ver=quoted?'V'+s.rev:'待生成',round=s.round?'第 '+s.round+' 轮':'待送审';
 const check=planned?parts().filter(i=>s.checked[i]).length+' / '+parts().length:'待核对';
 const dual=m.dual?'技术 + 财务':'仅技术',assignedLabel=s.round?round:'尚未分派';
 const sent=s.status==='已交付',ok=sent||s.status==='已批准',returned=e.resolve.style==='closed';
 const phase=k=>e[k].label;
 const reviewFlag=k=>e[k].style==='live'?'等待决定':phase(k);
 const cards={
  ...common,
  register:['客户与项目登记',['商机编号',s.id],['客户编号','ACME'],['负责人','销售']],
  submit:['销售提交 / 岗位分派',['版本',ver],['审批方式',quoted?dual:'待核价'],['受派任务',s.round?round:phase('submit')]],
  resolve:['本轮审批 / 结果汇总',['审批轮次',s.round?round:'待创建'],['必审岗位',quoted?dual:'待分派'],
   ['本轮进度',s.status==='待审批'&&!owner?'待汇总':phase('resolve')]],
  apply:['销售申请 / 有效性核对',['批准版本',ok?ver:'待批准'],['申请岗位','销售'],['交付申请',phase('apply')]]
 };
 if(owner){
  cards.register.push(['商机标题',titleOf(s)]);
  cards.confirm=['数量与服务范围',['需求版本',confirmed?'V'+(s.reqRev||1):'待确认'],['园区数量',q?s.sites.length+' 个':'待核实'],['读头总数',q?q[0]+' 个':'待核实']];
  cards.plan=['按园区生成配置清单',['控制器',planned?q[1]+' 台':'待计算'],['统一平台',planned?(s.platform?'1 套':'不需要'):'待核实'],['安装调试',planned?(s.install?'1 项':'不需要'):'待核实']];
  cards.plan.push(['知识版本',planned?'K1':'待生成'],['引用状态',!planned?'待核验':s.stale?'已失效':'可定位'],['逐项核验',check]);
  cards.pack=['报价单 / 方案 / 清单',['报价单、部署方案','HTML'],['引用与文件清单','CSV / JSON'],['生成状态',phase('pack')]];
  cards.download=['交付中心 / 授权取件',['文件数量',sent?'4 份':'待生成'],['取件权限',sent?s.revoked?'已撤销':'仅负责人':'待校验'],['本机取件',phase('download')]]
 }
 if(finance){
  cards.price=['含税报价与预算核对',['报价版本',ver],['申请优惠',c?s.disc+'%':'待核价'],[returned?'修订状态':'含税金额',returned?'待修订':c?yen(c.gross):'待核价']]
 }
 if(tech){
  cards.tech=['园区容量与选型依据',['控制器配置',planned?q[1]+' 台':'待核对'],['证据版本',planned?'K1':'待核对'],['技术审核',reviewFlag('tech')]]
 }
 if(!m.dual&&quoted)cards.fin=['本轮只需技术审核',['审批方式','单审'],['财务任务','未分派'],['财务审核','无需参与']];
 else if(finance){
  cards.fin=['价税明细与预算核对',['含税金额',c?yen(c.gross):'待核价'],['预算核对',c?c.room>=0?'预算内':'超出预算':'待核对'],['财务审核',reviewFlag('fin')]]
 }
 if(!owner){
  const other=s.role==='tech_1'?'fin':'tech';
  if(m.dual)cards[other]=['并行任务 / 岗位隔离',['任务轮次',assignedLabel],['审查明细','仅受派人'],['岗位决定','不可见']];
  cards.download=['交付中心 / 授权取件',['交付状态',sent?'已交付':'未交付'],['文件预览','仅销售'],['取件记录','仅销售']]
 }
 if(owner&&e.price.style==='hold'&&!returned)cards.price[3]=['超出预算',yen(-c.room)];

 if(owner&&e.submit.style==='hold')cards.submit[3]=['送审检查',phase('submit')];
 if(owner&&e.download.style==='hold')cards.download[3]=['当前状态','禁止取件'];
 return cards
}
function stageKeyInfo(t,m){
 if(!m.access)return t.role;
 if(t.style==='hold'||t.style==='closed'||t.style==='skip'||t.style==='other')return t.label;
 const owner=sales(),technical=owner||s.role==='tech_1',c=owner||s.role==='fin_1'?calc():null;
 const ver=s.quote&&ready(s)?'V'+s.rev:'';
 const planned=s.confirmed&&s.planned;
 switch(t.key){
  case 'register':return s.id+' · ACME';
  case 'confirm':return s.confirmed&&technical?`${s.sites.length} 个园区 · ${qtyFor(s)[0]} 个读头`:s.confirmed?'需求已确认':'销售核对需求';
  case 'plan':return !planned?'按园区生成清单':!technical?'已核验配置':ready()&&s.quote?`${parts().length} 项配置已核验`:t.label;
  case 'price':return c?`${ver} · ${yen(c.gross)}`:ver?`报价 ${ver}`:'按配置核价';
  case 'submit':return s.round?`第 ${s.round} 轮 · ${m.dual?'双人审批':'技术单审'}`:'由销售发起';
  case 'tech':return t.label==='本轮已关闭'?t.label:t.style==='passed'?'配置核对通过':'容量与选型依据';
  case 'fin':return t.label==='本轮已关闭'?t.label:t.style==='passed'?'核价通过':'价税与预算核对';
  case 'resolve':return s.round?t.label:'等待送审';
  case 'apply':return t.style==='passed'?`已申请交付 ${ver}`:'由销售负责人申请';
  case 'pack':return t.style==='passed'?t.label:'报价、方案与清单';
  case 'download':return t.style==='later'?'仅销售负责人取件':t.label;
 }
}
function stageStatus(t,m){
 if(!m.access)return '说明';
 if(t.style==='passed')return ['tech','fin'].includes(t.key)?'已同意':'已完成';
 if(t.style==='skip')return '跳过';
 if(t.style==='other')return '受限';
 if(t.style==='closed')return '已关闭';
 if(t.style==='hold')return t.key==='price'&&m.entries.resolve.style==='closed'?'待修订':'受阻';
 if(t.key==='resolve'&&s.status==='待审批')return '待汇总';
 if(t.label==='本轮已关闭')return '已关闭';
 if(t.style==='live')return ['tech','fin'].includes(t.key)?sales()?'待审核':'待我审':t.key==='download'?'待取件':'待销售';
 return '未开始'
}
function stageFacts(m,t){
 if(!m.access)return '<p>仅展示通用流程。切换到销售负责人或本轮受派身份，可查看项目进度。</p>';
 const [summary,...fields]=progressRows(m)[t.key];
 return `<div class="fact-list"><b>${esc(summary)}</b>${fields.map(([k,val])=>line(esc(k),esc(val))).join('')}</div>`
}
function stageDescription(m,t){
 if(!m.access)return t.role===t.title?'仅受派人可处理自己的任务。':'此环节由'+t.role+'负责。';
 if(t.style==='skip')return '当前版本只需技术审核。';
 if(t.style==='other')return '本视图仅显示本人任务和轮次结果。';
 if(!sales()&&t.role!==roles[s.role]&&t.key!=='resolve')return '此环节由'+t.role+'处理。可从受派任务了解本轮结果。';
 if(t.style==='hold'){
  if(t.key==='price')return s.reject?'驳回原因为“'+s.reject+'”。请销售修订后重新送审。':s.status==='已过期'?'当前报价已过期，修订后方可送审。':'总额超出预算。请先调整报价。';
  if(t.key==='plan')return '选型依据已失效，恢复资料后请逐项核验。';
  if(t.key==='pack')return '请核对原申请并重试，避免重复生成。';
  if(t.key==='download')return '取件权限已撤销，本次不能预览和下载。'
 }
 return t.desc
}
function progressDiagram(m){
 const v=progressView,entries=m.entries,focus=v.focus||m.current;
 const related=k=>v.edge!==''?routes[v.edge].slice(0,2).includes(k):focus===k;
 const waiting=t=>t.style==='live'||t.style==='hold';
 const nodes=Object.values(entries).map(t=>{
  const marker=waiting(t)?'<i class="status-beacon" aria-hidden="true"></i>':'';
  return `<button type="button" class="stage stage-${t.style}${waiting(t)?' is-waiting':''}${related(t.key)?' is-picked':''}" data-step="${t.key}" data-act="progress-node-${t.key}" aria-pressed="${focus===t.key}" style="left:${t.x}px;top:${t.y}px">
   <span class="stage-title"><b>${t.title}</b><span class="stage-badge">${marker}${stageStatus(t,m)}</span></span>
   <span class="stage-key">${esc(stageKeyInfo(t,m))}</span></button>`
 }).join('');
 const edges=routes.map(([a,b,d,desc,caption,x,y],i)=>{
  const back=a==='resolve'&&b==='price',from=entries[a],to=entries[b],returned=entries.resolve.style==='closed';
  const selected=String(i)===v.edge;
  const skipped=(!m.dual&&m.access&&s.quote&&(a==='fin'||b==='fin'));
  const flow=!skipped&&waiting(to)&&(back?returned:(!returned&&from.style==='passed'));
  const state=back?'return':skipped?'later':flow&&to.style==='hold'?'return':flow?'live':
   from.style==='passed'&&(to.style==='passed'||b==='resolve')?'passed':'later';
  const faint=skipped||v.filter&&!related(a)&&!related(b);
  const width=caption?caption.length*13+14:0;
  return `<g data-act="progress-edge-${i}" role="button" tabindex="0" class="path route-${state}${flow?' is-flowing':''}${selected?' picked-edge':''}${faint?' faded':''}" aria-label="${from.title}至${to.title}，${desc}">
   <path class="path-hit" d="${d}"/><path class="path-stroke" d="${d}" marker-end="url(#tip-${state})"/>
   ${flow?`<path class="path-light" d="${d}"/>`:''}
   ${caption?`<rect x="${x-width/2}" y="${y-11}" width="${width}" height="22" rx="3" class="edge-caption"/>
   <text x="${x}" y="${y}" dominant-baseline="central" text-anchor="middle">${caption}</text>`:''}</g>`
 }).join('');
 const defs=['passed','live','later','return'].map(k=>`<marker id="tip-${k}" class="route-${k}" markerUnits="userSpaceOnUse" markerWidth="12" markerHeight="12" refX="11" refY="6" orient="auto"><path d="M0 1 L12 6 L0 11 Z" fill="currentColor"/></marker>`).join('');
 return `<svg class="trace-lines" width="940" height="616" viewBox="0 0 940 616" fill="none"><defs>${defs}</defs>${edges}</svg>
 <div class="map-lane first">01　销售跟进</div><div class="map-lane second">02　人工审批</div><div class="map-lane third">03　销售交付</div>
 <div class="branch-name">${m.dual?'并行审核':'技术单审'}</div>${nodes}`
}
function motionToggle(){
 const paused=progressView.paused;
 return btn(paused?'播放动效':'暂停动效','progress-motion',paused?'play':'pause','quiet')
}
function applyMapMotion(){
 const map=$('.trace-map');
 if(!map)return;
 map.classList.toggle('no-pulse',progressView.paused);
 for(const target of map.querySelectorAll('[data-act="progress-motion"]'))target.outerHTML=motionToggle()
}
function switchBoard(show){
 const map=$('.trace-map');
 if(!map)return;
 map.classList.toggle('board-mode',show);
 for(const el of [$('aside'),$('.bar'),$('.heading'),$('.trace-side')])el.inert=show;
 Object.assign(progressView,{zoom:1,x:0,y:0});
 placeDiagram();
 $(show?'.board-exit':'[data-act="progress-board"]').focus({preventScroll:true})
}
document.addEventListener('keydown',e=>{
 if(e.key!=='Escape'||modal.open)return;
 if($('#stage-pop:not([hidden])'))hideStageInfo();
 else if($('.board-mode'))switchBoard(false)
});
function progressPage(){
 const m=progressModel(),v=progressView,options=progressOptions();
 const title=m.access?`${s.id}　/　${sales()?esc(titleOf(s)):roles[s.role]+' · 受派任务'}${s.quote?'　/　报价 V'+s.rev:''}`:'销售到交付 · 通用流程';
 const switcher=options.length>1||!m.access&&options.length?`<select class="deal-select" aria-label="切换项目" name="progressDeal">${!m.access?'<option value="">选择受派项目</option>':''}${options.map(d=>`<option value="${d.id}" ${d===s?'selected':''}>${d.id}${sales()?' · '+esc(titleOf(d)):''}</option>`).join('')}</select>`:'';
 const roleBar=`<div class="work-roles" role="group" aria-label="切换演示岗位">${['sales_1','tech_1','fin_1'].map((r,i)=>`<button type="button" aria-pressed="${s.role===r}" data-act="as-${r}">${['销售','技术','财务'][i]}</button>`).join('')}</div>`;
 const tools=switcher+roleBar+(sales()?action('新建商机','go17','plus'):reviewer()?jump(23,'我的待办'):btn('切换身份','roles','users'));
 const settings=`<div class="row trace-settings"><button class="trace-local" data-act="progress-filter" aria-pressed="${v.filter}" type="button">仅看关联线</button>
 ${tool('缩小','progress-out','minus')}<output id="scaleLabel">100%</output>${tool('放大','progress-in','plus')}${btn('适应画布','progress-fit')}${btn('大图','progress-board')}</div>`;
 const legend=`<div class="trace-legend"><span>已完成</span><span>待处理</span><span>未开始</span><span>受阻</span></div>`;
 const map=`<section class="trace-map panel">
 <header class="between"><div class="row"><h2>销售到交付</h2>${legend}</div>${settings}</header>
 <div class="trace-narrow between"><button type="button" data-act="progress-locate" class="row">${ico('route')}${esc(m.summary)}${ico('chevron-right')}</button>${motionToggle()}</div>
 <div class="trace-viewport" role="group" aria-label="流程图，可用方向键平移，用加减键缩放" tabindex="0"><div class="trace-plane">${progressDiagram(m)}</div></div>
 <div class="trace-bottom between"><span class="row">${ico('mouse-pointer-click')}悬停看详情，点击卡片固定，点击连线看条件</span><div class="row">${motionToggle()}${btn('定位当前步骤','progress-locate','route','quiet')}</div></div>
 <div role="tooltip" id="stage-pop" hidden></div>
 <button type="button" class="board-exit" data-act="progress-exit" title="退出大图 (Esc)" aria-label="退出大图">${ico('x')}</button>
 </section>`;
 return {sub:title,tools,body:`<div class="trace-layout">${map}<section class="panel trace-side"><div class="trace-now"><div class="row">${ico('route')}<span>${m.access?'当前进度':'岗位视图'}</span></div><h2>${esc(m.summary)}</h2></div><div id="stage-detail" aria-live="polite">${progressDetail(m)}</div></section></div>`}
}
function updateProgress(){
 const m=progressModel(),plane=$('.trace-plane');
 if(!plane)return;
 plane.innerHTML=progressDiagram(m);
 $('#stage-detail').innerHTML=progressDetail(m)
}
function placeDiagram(){
 hideStageInfo();
 const plane=$('.trace-plane'),port=$('.trace-viewport'),v=progressView;
 if(!plane)return;
 const fit=Math.min(port.clientWidth/boardSize.w,port.clientHeight/boardSize.h);
 const scale=Math.max(.1,fit*v.zoom);
 const left=(port.clientWidth-boardSize.w*scale)/2,top=(port.clientHeight-boardSize.h*scale)/2;
 const rangeX=Math.max(0,-left+48),rangeY=Math.max(0,-top+48);
 v.x=Math.min(rangeX,Math.max(-rangeX,v.x));
 v.y=Math.min(rangeY,Math.max(-rangeY,v.y));
 v.scale=scale;
 plane.style.transform=`translate(${left+v.x}px,${top+v.y}px) scale(${scale})`;
 $('#scaleLabel').textContent=Math.round(scale*100)+'%'
}
function zoomProgress(ratio,mx=0,my=0){
 const v=progressView,before=v.zoom;
 v.zoom=Math.max(.65,Math.min(2.8,before*ratio));
 v.x=mx+(v.x-mx)*(v.zoom/before);
 v.y=my+(v.y-my)*(v.zoom/before);
 placeDiagram()
}
function progressAction(a){
 hideStageInfo();
 const v=progressView,[,type,value]=a.split('-');
 if(type==='motion'){
  v.paused=!v.paused;applyMapMotion();
  Array.from(document.querySelectorAll('[data-act="progress-motion"]')).find(b=>b.offsetWidth)?.focus({preventScroll:true});return
 }
 if(type==='board'||type==='exit')return switchBoard(type==='board');
 if(type==='take'&&sales()&&s.status==='待审批'&&roleIds().includes(value)&&!s.yes.includes(value)){
  closeModal();s.role=value;$('#toast').textContent='';return go(6)
 }
 if(type==='in'||type==='out')return zoomProgress(type==='in'?1.18:1/1.18);
 if(type==='fit'||type==='locate'){
  Object.assign(v,{zoom:1,x:0,y:0});
  placeDiagram();
  if(type==='fit')return;
  v.edge='';v.focus=''
 }else if(type==='node'){v.focus=value;v.edge=''}
 else if(type==='edge'){v.edge=value;v.focus=routes[+value][1]}
 else if(type==='filter'){
  v.filter=!v.filter;$('.trace-local').setAttribute('aria-pressed',v.filter)
 }else return;
 const refocus=document.activeElement?.dataset?.act===a;
 updateProgress();
 if(type==='locate'){
  const card=$('.stage.is-picked');
  card.focus({preventScroll:true});card.scrollIntoView({block:'nearest'});return
 }
 if(($('.board-mode')||innerWidth<=900)&&['node','edge'].includes(type)){
  popup(type==='edge'?'流转条件':'步骤详情',progressDetail(progressModel()));return
 }
 if(refocus){$(`[data-act="${a}"]`)?.focus({preventScroll:true});hideStageInfo()}

}
function hideStageInfo(){
 const tip=$('#stage-pop');
 if(!tip)return;
 clearTimeout(tip.hideTimer);
 $('.stage[aria-describedby="stage-pop"]')?.removeAttribute('aria-describedby');
 tip.hidden=true;tip.replaceChildren()
}
function attachStageInfo(port){
 const tip=$('#stage-pop');
 const deferHide=()=>{clearTimeout(tip.hideTimer);tip.hideTimer=setTimeout(hideStageInfo,150)};
 function show(card){
  if(!card||!card.isConnected||modal.open||innerWidth<=900||port.classList.contains('panning'))return;
  clearTimeout(tip.hideTimer);
  if(card.getAttribute('aria-describedby')==='stage-pop')return;
  hideStageInfo();
  const m=progressModel(),t=m.entries[card.dataset.step];
  card.setAttribute('aria-describedby','stage-pop');
  tip.innerHTML=`<div class="between"><strong>${t.title}</strong><small>${t.role===t.title?t.label:t.role}</small></div>${stageFacts(m,t)}<p>${esc(stageDescription(m,t))}</p>`;
  tip.hidden=false;
  const r=card.getBoundingClientRect(),w=tip.offsetWidth,h=tip.offsetHeight;
  const right=r.right+12,left=r.left-w-12;
  let x=right+w<=innerWidth-12?right:left>=12?left:r.left+(r.width-w)/2;
  let y=r.top+(r.height-h)/2;
  if(t.y===54||t.y===508||(x<r.right&&x+w>r.left)){
   x=r.left+(r.width-w)/2;
   y=r.bottom+h+12<innerHeight?r.bottom+12:r.top-h-12
  }
  tip.style.left=Math.max(12,Math.min(x,innerWidth-w-12))+'px';
  tip.style.top=Math.max(12,Math.min(y,innerHeight-h-12))+'px'
 }
 port.addEventListener('pointerover',ev=>{
  const card=ev.target.closest('.stage');
  if(ev.pointerType==='touch'||!card||card.contains(ev.relatedTarget))return;
  show(card)
 });
 port.addEventListener('pointerout',ev=>{
  const card=ev.target.closest('.stage');
  if(card&&!card.contains(ev.relatedTarget))deferHide()
 });
 tip.onpointerenter=()=>clearTimeout(tip.hideTimer);
 tip.onpointerleave=deferHide;
 port.addEventListener('focusin',e=>{if(e.target.matches('.stage:focus-visible'))show(e.target)});
 port.addEventListener('focusout',hideStageInfo);
 port.addEventListener('pointerdown',hideStageInfo);
}
window.addEventListener('scroll',()=>{if(page===26)hideStageInfo()},{passive:true});
function mountProgress(){
 const port=$('.trace-viewport'),v=progressView;
 applyMapMotion();placeDiagram();attachStageInfo(port);
 const picker=$('[name="progressDeal"]');
 if(picker)picker.onchange=()=>{if(selectDeal(picker.value))draw()};
 port.addEventListener('wheel',e=>{
  if(e.ctrlKey||innerWidth<=900)return;
  e.preventDefault();
  const rect=port.getBoundingClientRect();
  zoomProgress(Math.exp(-Math.sign(e.deltaY)*.13),e.clientX-rect.left-rect.width/2,e.clientY-rect.top-rect.height/2)
 },{passive:false});
 let drag=null;
 port.onpointerdown=e=>{
  if(e.button!==0||e.target.closest('[data-act]')||innerWidth<=900)return;
  drag=[e.clientX-v.x,e.clientY-v.y];port.setPointerCapture(e.pointerId);port.classList.add('panning')
 };
 port.onpointermove=e=>{if(drag){v.x=e.clientX-drag[0];v.y=e.clientY-drag[1];placeDiagram()}};
 port.onlostpointercapture=port.onpointercancel=()=>{drag=null;port.classList.remove('panning')};
 port.onkeydown=e=>{
  const action=e.target.closest('g[data-act]')?.dataset.act;
  if(action&&['Enter',' '].includes(e.key)){e.preventDefault();return progressAction(action)}
  if(['+','=','-','0'].includes(e.key)){e.preventDefault();return progressAction('progress-'+(e.key==='-'?'out':e.key==='0'?'fit':'in'))}
  if(!e.key.startsWith('Arrow'))return;
  e.preventDefault();
  v.x+=(e.key==='ArrowLeft'?1:e.key==='ArrowRight'?-1:0)*48;
  v.y+=(e.key==='ArrowUp'?1:e.key==='ArrowDown'?-1:0)*48;
  placeDiagram()
 }
}
window.addEventListener('resize',()=>{
 if(page!==26)return;
 if(innerWidth<=900&&$('.board-mode'))switchBoard(false);
 placeDiagram()
});
