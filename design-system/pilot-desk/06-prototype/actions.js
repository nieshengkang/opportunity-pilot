const modal=$('dialog');
let trigger,decisionKey;
function popup(title,body,tools='',wide=false){
 if(!modal.open)trigger=document.activeElement;
 decisionKey=[s.id,s.role,s.rev,s.round,s.status].join('/');
 modal.className=wide?'wide':'';
 modal.innerHTML=`<header class="between"><h2 id="modalTitle">${title}</h2>${tool('关闭','close','x')}</header><div class="pad stack">${body}</div>${tools?`<footer class="row">${btn('取消','close')}${tools}</footer>`:''}`;
 if(!modal.open)modal.showModal();
 (modal.querySelector('input,textarea')||modal.querySelector('button')).focus()
}
function closeModal(){if(modal.open){modal.close();trigger?.focus();modal.replaceChildren()}}
modal.addEventListener('cancel',e=>{e.preventDefault();closeModal()});
const roleDialog=()=>popup('切换演示身份',`<div>${rolesList()}</div>`);
function findPages(q){
 return names.map((v,n)=>n&&allowed(n)&&(v+id(n)).toLowerCase().includes(q.toLowerCase())?jump(n):'').join('')||note('未找到匹配页面。请更换关键词。')+btn('清空搜索','clear')
}
function search(){
 popup('搜索页面',`<label>页面名或编号<input name="query" type="search" autocomplete="off"></label><div class="links" id="results">${findPages('')}</div>`)
}
function inputError(msg){
 const field=modal.querySelector('textarea');
 field.setAttribute('aria-invalid','true');field.focus();$('#hint').textContent=msg
}
function reasonBox(title,a,limit){
 popup(title,`<label>${limit===100?'驳回':'修订'}原因<textarea name="reason" rows="3" maxlength="${limit}" autocomplete="off" required></textarea></label><p id="hint" role="alert">必填，最多 ${limit} 字。</p>`+(limit===200?note('保存后旧版失效，原审批不会继承。','warn'):note('驳回会结束本轮审批。','warn')),action('确认'+(limit===100?'驳回':'修订'),a))
}
function feedback(){
 if(!$('#siteHint'))return;
 const ok=s.sites.every(n=>/^[1-9]\d{0,2}$/.test(n)),total=s.sites.reduce((v,n)=>v+Number(n),0);
 $('#siteHint').className=ok&&total===240?'positive':'negative';
 $('#siteHint').textContent=!ok?'请填写三个园区的正整数数量，不可假设均分。':total!==240?`合计 ${total} 个，应为 240 个。`:`合计 240 个，需要 ${s.sites.reduce((v,n)=>v+Math.ceil(+n/20),0)} 台控制器。`;
 return ok&&total===240
}
function changeMessage(missing){stopMatch();
 s.message=missing?req.replace('各园区 80 个，',''):req;s.sites=missing?['','','']:['80','80','80'];s.matched=false;unconfirm();draw()
}
document.addEventListener('input',e=>{
 const el=e.target,n=el.name;
 if(n==='query')$('#results').innerHTML=findPages(el.value.trim());
 if(n==='trial'){
  s.trial=el.value;el.setAttribute('aria-invalid',!calc(s.trial));
  $('.split>.stack').innerHTML=note(calc(s.trial)?'折扣已改变。按回车或点重新计算查看新金额。':'折扣须为 0 至 10，最多四位小数。',calc(s.trial)?'':'bad');
  $('[data-act="revise"]').disabled=true
 }
 if(page===3&&!s.record&&n?.startsWith('site')&&editable()){
  s.sites[+n.at(-1)]=el.value;unconfirm();feedback();
  $('.heading .badge').textContent='待确认';
  const result=$('.split>.stack:last-child .pair:nth-child(2)>span:last-child');
  if(result)result.textContent='待确认'
 }
 if(page===12&&sales()&&n?.startsWith('check')&&editable()&&!s.stale){s.checked[+n.at(-1)]=el.checked;draw();$('[name="'+n+'"]').focus()}
});
document.addEventListener('keydown',e=>{
 if(e.key==='Escape'&&menu){menu=false;draw();return}
 if(e.key==='Enter'&&e.target.name==='trial'){e.preventDefault();draw()}
 if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();if(!modal.open)search()}
});
document.addEventListener('click',e=>{
 const el=e.target.closest('[data-act]');if(!el||el.disabled)return;
 const a=el.dataset.act,c=calc();
 if(a.startsWith('progress-')&&page===26)return progressAction(a);
 if(a==='close')return closeModal();
 if(a==='menu'){if(matchMedia('(max-width: 60rem)').matches)menu=!menu;else if(page===26&&innerWidth<=1190){mapExpanded=!mapExpanded;collapsed=false}else collapsed=!collapsed;return draw()}
 if(a==='search')return search();
 if(a==='clear'){$('[name=query]').value='';$('#results').innerHTML=findPages('');return $('[name=query]').focus()}
 if(a==='help')return popup('操作指南',`<p>这是合成样例。金额、权限与有效期仅用于演示。所有输入保存在当前页面，刷新清空。</p><p>销售提交后，请用左下角身份切换到技术、财务，分别确认，再回到销售申请交付。</p><p>按 Ctrl K 搜索有权访问的页面。按 Esc 关闭弹窗。</p>`+btn('切换演示身份','roles','users'));
 if(a==='reset')return popup('重置演示？','将清空本页的修订、审批、交付和演练进度，恢复初始报价。',action('确认重置','resetNow'));
 if(a==='resetNow'){history.replaceState({}, "", location.pathname+"?scene=D04");location.reload();return}
 if(a==='roles')return roleDialog();
 if(a.startsWith('as-')){
  closeModal();s.duplicate=false;s.role=a.slice(3);$('#toast').textContent='';
  if(page===26)return go(26);
  return go(sales()&&s.round?(['已批准','已交付'].includes(s.status)?7:6):home())
 }
 if(a.startsWith('go')){closeModal();return go(+a.slice(2))}
 if(a.startsWith('acc-')&&sales())return accountAction(a,el);
 if(a.startsWith('task-'))return taskAction(a,el);
 if(a.startsWith('op-'))return opAction(a,el);
 if(a.startsWith('cite')&&(sales()||assigned()&&s.role==='tech_1'))return popup('选型依据',evidence(+a.at(-1)));
 if(['okApprove','okReject','okSubmit','okDeliver','okRevise'].includes(a)){
  if(decisionKey!==[s.id,s.role,s.rev,s.round,s.status].join('/')){closeModal();return toast('版本或轮次已改变，请重新核对。')}
 }
 if(reviewer()&&s.status==='待审批'&&roleIds().includes(s.role)&&!s.yes.includes(s.role)){
  if(a==='approve')return popup('确认同意？',`仅处理 ${roles[s.role]} 的 V${s.rev} 第 ${s.round} 轮任务。`,action('确认同意','okApprove'));
  if(a==='reject')return reasonBox('驳回当前版本','okReject',100);
  if(a==='okApprove'||a==='okReject'){
   if(a==='okReject'){
    const t=$('textarea').value.trim();if(!t||t.length>100)return inputError('请填写 1 至 100 字理由。');
    s.status='已驳回';s.reject=t;s.rejectedBy=s.role
   }else{s.yes.push(s.role);if(roleIds().every(r=>s.yes.includes(r)))s.status='已批准'}
   closeModal();go(23);return toast('已记录本人的决定')
  }
 }
 if(a==='expire'&&(sales()||assigned()&&s.status==='待审批'&&!s.yes.includes(s.role))&&['待审批','已批准'].includes(s.status)){s.status='已过期';draw();return toast('模拟到期，本轮已关闭')}
 if(!sales())return;
 if(a==='source')return popup('客户原话 '+esc(s.record?.message_id??'m-001'),esc(s.message||'未登记原话'));
 if(a==='plan'&&s.record&&s.confirmed&&!s.planned&&!s.quote){
  closeModal();s.planned=true;go(12);return toast('已按需求 V'+s.reqRev+' 生成方案，请逐项核验。')
 }
 if(a==='createQuote'&&page===12&&ready()&&!s.quote){
  s.quote=true;go(4);return toast('已生成报价 V1，可试算折扣或提交审批。')
 }
 if(a==='match')return startMatch();if(a==='cancelMatch'){stopMatch();return draw()}
 if(editable()&&a==='stale'&&page===12){s.stale=!s.stale;s.checked.fill(false);return draw()}
 if(editable()&&!s.record){
  if(a==='switchMsg'||a==='missing')return changeMessage(a==='missing'||s.message.includes('各园区 80 个'));
  if(a==='fill'){changeMessage(false);return feedback()}
  if(a==='confirmReq'){
   if(!feedback())return $('[name=site0]').focus();
   if(!s.confirmed)s.checked.fill(false);s.confirmed=true;return go(12)
  }
 }
 if(!c)return;
 if(a==='recoverGuard'){s.guard='';return draw()}
 if(a==='retryPackage'&&s.retry&&s.status==='已批准'&&roleIds().every(r=>s.yes.includes(r))){
  s.retry='';s.status='已交付';draw();return toast('已确认同一申请生成 1 个演示包')
 }
 if(a==='preview')return popup(`报价预览 V${s.rev}`,quoteTable(c)+totals(c)+note('仅供内部核对，交付须另行申请。'),'',true);
 if(a==='formula')return popup('计算依据',`<p>按 PL-01 逐行计算，未税单价乘数量，再乘（1 − 折扣率），四舍五入至分。</p><p>用每行折后未税金额乘 13%，逐行舍入至分，再汇总。</p>`+line('折后未税',yen(c.net))+line('税额',yen(c.tax)));
 if(a==='submit'&&!s.guard&&s.status==='草稿'&&c.room>=0)return popup('提交审批',line('报价版本','V'+s.rev)+line('含税总额',yen(c.gross))+line('受派岗位',roleIds().map(r=>roles[r]).join('、'))+note('仅在确认后创建任务。送审后调整需另建版本。'),action('确认送审','okSubmit'));
 if(a==='okSubmit'&&!s.guard&&s.status==='草稿'&&c.room>=0){s.round++;s.status='待审批';closeModal();return go(6)}
 if(a==='late')return popup('旧回调已拦截',note('旧任务版本不符，当前审批没有变化。','warn')+line('当前版本','V'+s.rev));
 if(a==='undo'||a==='restore'||a.startsWith('trial')){
  s.trial=String(a==='restore'?s.history.at(-1).disc:a==='undo'?s.disc:a.slice(5));return go(13)
 }
 if(a==='recalc')return draw();
 if(a==='revise'&&s.guard==='price')return go(4);
 if(a==='revise'&&calc(s.trial)&&s.status!=='已交付')return reasonBox('保存为 V'+(s.rev+1),'okRevise',200);
 if(a==='okRevise'&&calc(s.trial)&&s.status!=='已交付'){
  const t=$('textarea').value.trim();if(!t||t.length>200)return inputError('请填写 1 至 200 字原因。');
  s.history.push({disc:s.disc,rev:s.rev,review:taskArchive()});Object.assign(s,{rev:s.rev+1,reason:t,disc:+s.trial,status:'草稿',round:0,yes:[],reject:'',rejectedBy:'',duplicate:false});
  closeModal();return go(5)
 }
 if(a==='deliver'&&!s.retry&&s.status==='已批准')return popup('申请当前版本交付',line('V'+s.rev,yen(c.gross))+note('仅生成本地演示包。'),action('确认申请','okDeliver'));
 if(a==='okDeliver'&&!s.retry&&s.status==='已批准'&&roleIds().every(r=>s.yes.includes(r))){s.status='已交付';closeModal();return draw()}
 if(a==='revoke'&&s.status==='已交付'){s.revoked=!s.revoked;return draw()}
 if(a==='download')download()
});
draw();
if(!location.hash){
 const initial={quotePreview:'preview',submitForm:'submit',rejectForm:'reject',acceptForm:'approve',reviseForm:'revise',deliveryForm:'deliver',quoteFile:'task-preview-0',proposalFile:'task-preview-1',citationFile:'task-preview-2',manifestFile:'task-preview-3',originalEvidence:'cite0',reviewHistory:'task-filter-ALL',duplicateDecision:'task-filter-ALL'};
 if(Object.hasOwn(initial,scene)){
  const opener=document.querySelector('[data-act="'+initial[scene]+'"]');
  if(!opener||opener.disabled)window.sceneError='初始动作不可用 '+scene;
  else opener.click();
 }
}

