'use strict';

const taskFilters={PENDING:'待处理',APPROVED:'已同意',REJECTED:'已驳回',EXPIRED:'已过期',CANCELLED:'已取消',ALL:'全部记录'};
const taskFiles=[['报价单','quote.html'],['部署方案','proposal.html'],['引用清单','citations.csv'],['文件清单','manifest.json']];
const taskErrors={
 not_found:['不可见',404,'无法打开此页面','页面不存在或当前身份无法访问。','返回工作区'],
 version_mismatch:['版本冲突',412,'版本已变化','本次操作未提交。请重新打开当前版本，核对内容后再决定。','核对当前报价'],
 quote_expired:['报价过期',409,'报价已过有效期','该版本不能送审、交付或下载。请重新核对计价依据，修订后再送审。','前往修订']
};
let taskErrorCode=params.get('error')||(scene==='conflict'?'version_mismatch':scene==='pastDue'?'quote_expired':'not_found');
let taskFilter={};

// Revision replaces only outstanding assignments. Prior decisions stay read-only.
function taskArchive(replacing=true,d=s){
 if(!d.round)return null;
 const c=calc(d.disc,d);
 if(!c)return null;
 return {id:d.id,rev:d.rev,round:d.round,assignees:roleIds(d),yes:[...d.yes],rejectedBy:d.rejectedBy,
  rejection:d.reject,status:replacing&&d.status==='待审批'?'已取消':d.status,disc:d.disc,sites:[...d.sites],c};
}
const taskKey=t=>t.id+'-'+t.rev;
const historyKey=t=>t.id==='OP-001'?String(t.rev):taskKey(t);
function taskRecords(){
 if(!reviewer())return [];
 const saved=[];
 for(const d of ledgers.values()){
  if(assigned(d)){
   const current=taskArchive(false,d);
   if(current)saved.push(current);
  }
  for(const h of [...d.history].reverse()){
   if(h.review?.id===d.id&&h.review.assignees.includes(s.role))saved.push(h.review);
  }
 }
 return saved.map(t=>{
  const outcome=t.yes.includes(s.role)?'APPROVED':t.rejectedBy===s.role?'REJECTED':
   t.status==='待审批'?'PENDING':t.status==='已过期'?'EXPIRED':'CANCELLED';
  const base={id:t.id,rev:t.rev,round:t.round,status:t.status,outcome,rejection:t.rejection};
  return s.role==='tech_1'?{...base,sites:t.sites,items:t.c.rows.map(({i,qty})=>({i,qty}))}:{...base,disc:t.disc,c:t.c};
 });
}
function taskHistory(t){
 const tech=s.role==='tech_1';
 const detail=tech?table(['园区','读头数量','控制器'],t.sites.map((n,i)=>[siteName(i),esc(n)+' 个',Math.ceil(Number(n)/20)+' 台']))+
  t.items.map(({i,qty})=>line(goods[i]+'合计',qty+' '+units[i])).join('')+evidence()+(t.items.length>2?evidence(1):''):
  quoteTable(t.c)+line('价表 / 折扣','PL-01 / '+t.disc+'%')+line('税额（13%）',yen(t.c.tax))+line('含税总额',yen(t.c.gross))+line('预算 '+yen(t.c.budget),room(t.c));
 const rejection=t.status==='已驳回'?note('本轮驳回理由：'+esc(t.rejection),'warn'):'';
 popup(esc(t.id)+' / V'+t.rev+' / 第 '+t.round+' 轮',line('本人任务',taskFilters[t.outcome])+
  line('轮次状态',t.status==='已交付'?'已批准':t.status)+note('仅供查阅，无法再次决定。')+rejection+detail,'',true);
}
function taskChoices(entries,selected,prefix,label){
 return `<div class="row" role="group" aria-label="${label}">`+entries.map(([k,text])=>
  `<button type="button" class="btn ${selected===k?'selected':''}" data-act="task-${prefix}-${k}" aria-pressed="${selected===k}">${text}</button>`
 ).join('')+'</div>';
}
function taskScope(){return [s.id,s.role,s.rev,s.round,s.status,s.yes.includes(s.role)].join('/')}
function taskHandoff(){
 if(!assigned()||(!s.yes.includes(s.role)&&s.rejectedBy!==s.role))return '';
 const other=s.status==='待审批'&&roleIds().find(r=>r!==s.role);
 return panel('继续演示',pad(line(esc(s.id)+' / V'+s.rev,badge('本人已决定','good'))+
  (other?btn('切换至'+roles[other],'as-'+other,'users','primary'):'')+
  btn('返回销售身份','as-sales_1','briefcase-business',other?'':'primary')));
}
function taskInbox(){
 const records=taskRecords();
 const filter=taskFilter.scope===taskScope()?taskFilter.status:'PENDING';
 const shown=records.filter(t=>filter==='ALL'||t.outcome===filter);
 const filters=taskChoices(Object.entries(taskFilters),filter,'filter','按本人任务状态筛选');
 const list=shown.length?table(['商机编号','报价版本','审批轮次','本人任务','操作'],shown.map(t=>[
  esc(t.id),'V'+t.rev,'第 '+t.round+' 轮',
  badge(taskFilters[t.outcome],({APPROVED:'good',REJECTED:'bad',EXPIRED:'warn'})[t.outcome]),
  t.outcome==='PENDING'?action('核对任务',t.id===s.id?'go6':'task-open-'+taskKey(t),'clipboard-check'):btn('只读详情','task-history-'+historyKey(t),'eye')
 ]),'money'):pad(note(filter==='PENDING'?'暂无待处理任务。':'没有符合此条件的受派记录。')+
  (records.length?'<div>'+btn('查看全部记录','task-show-all','clipboard-list')+'</div>':''));
 return {sub:roles[s.role]+' / '+s.role,tools:jump(26,'项目进度')+btn('切换身份','roles','users'),
  body:split(panel('本人受派任务',pad(filters)+list+
    (assigned()&&s.yes.includes(s.role)?pad((s.duplicate?note('重复决定已忽略，本人的有效决定仍为 1 条，未新增任务。','good'):'')+btn('演练重复回调','task-duplicate','refresh-cw')):''),badge(shown.length+' 项')),
   taskHandoff()+tip('inspect','核对提示',s.role==='tech_1'?'核对各园区配置、设备依赖和选型依据。':'核对各行价格、税费和折扣，确认总额在预算内。')+
   panel('处理记录',pad(line('待处理',records.filter(t=>t.outcome==='PENDING').length+' 项')+
    line('本人已决定',records.filter(t=>['APPROVED','REJECTED'].includes(t.outcome)).length+' 项')+
    '<p class="muted">已决定、已取消或过期的任务只能查看。其他岗位的任务由受派人处理。</p>')))};
}

function taskCanReadFiles(d=s){
 return sales()&&ledgers.get(d.id)===d&&d.status==='已交付'&&!d.revoked&&!d.guard&&d.quote&&d.round>0&&ready(d)&&roleIds(d).every(r=>d.yes.includes(r));
}
function taskFileList(){
 const tools=jump(26,'项目进度')+jump(7,'返回交付中心');
 const others=Array.from(ledgers.values()).filter(d=>d!==s&&taskCanReadFiles(d));
 const switcher=others.length?panel('其他已交付商机',others.map(d=>
  `<button type="button" class="listitem" data-act="task-files-${esc(d.id)}"><span class="acc-text">${esc(titleOf(d))}<small>${esc(d.id)} / V${d.rev}</small></span>${ico('chevron-right')}</button>`).join('')):'';
 if(!taskCanReadFiles())return {sub:'本地演示包',tools,body:'<div class="stack">'+tip('pause','文件暂不可用',
  s.revoked?'取件权限已撤销，无法预览或下载。':'请先核对审批状态并完成交付。',jump(7,'查看交付状态','primary'))+switcher+'</div>'};
 const files=deliveryFiles();
 const list=taskFiles.map(([title,filename],i)=>`<div class="between bottom">
  <div class="row">${ico('file-text')}<div><h3>${title}</h3><small>${filename}　${files[filename].byteLength} 字节</small></div></div>
  <div class="row" role="group" aria-label="${title}">${btn('预览','task-preview-'+i,'eye')}${btn('下载','task-download-'+i,'download')}</div></div>`).join('');
 return {sub:esc(s.id)+' / V'+s.rev,tools,body:split(panel('交付文件',list,badge('已生成 4 件','good'))+switcher,
  panel('交付信息',pad('<h3 class="acc-text">'+esc(titleOf(s))+'</h3>'+line('商机编号',esc(s.id))+line('批准版本','V'+s.rev)+line('知识版本','K1')+line('价表','PL-01')+action('下载演示包','download','download')))+
  tip('ready','取件提示','文件来自同一份合成报价。下载只保存在本地，不会发送给客户。'))};
}
function taskPreview(i){
 const [title,filename]=taskFiles[i],bytes=deliveryFiles()[filename];
 const text=new TextDecoder().decode(bytes);
 // The two HTML files are built locally. Copy only text, table structure and cell labels.
 let detail='';
 if(i<2){
  const doc=new DOMParser().parseFromString(text,'text/html');
  for(const item of doc.body.children){
   const grid=item.matches('table')?item:item.querySelector('table');
   if(grid){
    const rows=Array.from(grid.rows,row=>Array.from(row.cells,cell=>esc(cell.textContent)));
    detail+=table(rows.shift(),rows,'money');
   }else if(item.classList.contains('totals')){
    detail+=Array.from(item.children,row=>line(...Array.from(row.children,v=>esc(v.textContent)))).join('');
   }else detail+='<p class="acc-text">'+esc(item.textContent)+'</p>';
  }
 }else detail='<div class="scroll" tabindex="0"><pre>'+esc(text)+'</pre></div>';
 popup(title+'预览',line(filename,bytes.byteLength+' 字节')+detail,action('下载此文件','task-download-'+i,'download'),true);
}

function taskError(code,interactive){
 const [,status,title,detail,recovery]=taskErrors[code];
 const target=code==='not_found'||!sales()?home():code==='quote_expired'&&s.status!=='已交付'?13:4;
 const back=target===home()&&(!sales()||code==='not_found')?'返回工作区':target===4?'核对当前报价':recovery;
 const choices=interactive?taskChoices(Object.entries(taskErrors).map(([k,v])=>[k,v[0]]),code,'error','切换错误样例'):'';
 return {sub:interactive?'离线错误样例':'访问受限',tools:choices,body:split(
  panel(title,pad(note(detail,'warn')+line('错误码',code)+'<div>'+jump(target,back,'primary')+'</div>'),badge('HTTP '+status,'bad')),
  tip('pause','恢复操作',code==='not_found'?'核对当前身份，从可见的工作区重新进入。':'请先核对最新状态。离线样例不会改动当前记录。',btn('切换身份','roles','users')))};
}
function taskPage(n){
 if(n===23&&reviewer())return taskInbox();
 if(n===24&&sales())return taskFileList();
 if(n===25)return taskError(Object.hasOwn(taskErrors,taskErrorCode)?taskErrorCode:'not_found',true);
 return taskError('not_found',false);
}
function taskAction(a,el){
 const [,which,...segments]=(a==='task-show-all'?'task-filter-ALL':a).split('-');
 const key=segments.join('-');
 if(page===23&&assigned()&&which==='duplicate'&&s.yes.includes(s.role)){
  s.duplicate=true;draw();return toast('重复回调不改变本轮结果')
 }
 if(page===23&&reviewer()&&which==='history'){
  const t=taskRecords().find(t=>historyKey(t)===key&&t.outcome!=='PENDING');
  if(t)return taskHistory(t);
  return toast('记录不可用，请重新核对。');
 }
 if(page===23&&reviewer()&&which==='open'){
  const t=taskRecords().find(t=>taskKey(t)===key&&t.outcome==='PENDING');
  if(t&&selectDeal(t.id))return go(6);
  return toast('任务已变化，请重新核对。');
 }
 if(page===24&&sales()&&which==='files'){
  const d=ledgers.get(key);
  if(d&&taskCanReadFiles(d)&&selectDeal(key))return go(24);
  return toast('文件暂不可用。');
 }
 if(page===24&&['preview','download'].includes(which)&&/^[0-3]$/.test(key)){
  if(!taskCanReadFiles()){closeModal();return draw()}
  if(which==='preview')return taskPreview(Number(key));
  closeModal();return download(taskFiles[key][1]);
 }
 if(page===23&&reviewer()&&which==='filter'&&Object.hasOwn(taskFilters,key)){
  taskFilter={scope:taskScope(),status:key};
 }else if(page===25&&which==='error'&&Object.hasOwn(taskErrors,key)){
  taskErrorCode=key;
 }else return;
 draw();
 document.querySelector(`button[aria-pressed="true"][data-act="task-${which}-${key}"]`)?.focus({preventScroll:true});
}
