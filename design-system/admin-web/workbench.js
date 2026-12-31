'use strict';
const demoMessage='三个园区共装 240 个读头，各园区 80 个，预算 36 万元含税。全新部署，需要统一平台和安装服务，申请打九二折。';
const prompts=[
  ['需求分析','提取数量和预算，标出未确认的信息。','note',11],
  ['方案生成','按园区核对容量，查看产品选型依据。','layers',12],
  ['报价试算','比较不同折扣，判断是否超出预算。','calc',13],
  ['知识变更','预览产品依赖调整及其影响。','book',14]
];
function resetDesk() {
  return {draft:demoMessage,history:[],active:-1,comparison:'5',messages:[],draftQuestion:''};
}
let deskState=resetDesk();
function intelligent(){
  const current=deskState.history[deskState.active];
  return `<div class="smart">
    ${heading('智能工作台','ACME　 /　三园区门禁项目　 /　OP-001',go(10,'多 Agent 协作',''))}
    <div class="request-label"><label for="intake">客户原话</label>${btn('exampleText','填入缺项样例','text','file')}</div>
    <div class="editor"><textarea aria-label="客户原话" id="intake" maxlength="1200" rows="4" placeholder="粘贴客户的需求记录，先核对归属商机">${esc(deskState.draft)}</textarea>
      <div class="between"><small>${icon('lock',14)} 本地样例，不发送到模型</small>${btn('lead','识别商机 '+icon('arrow',16),'primary')}</div></div>
    <div id="leadResult" role="status">${current?leadReply(current):''}</div>
    <div class="agent-shortcuts"><div class="between"><h2>按任务选择助手</h2>${btn('traceList','会话记录','text','history')}</div>
      ${prompts.map(([label,desc,ico,n],i)=>`<button data-act="go:${n}">${square(ico)}<div><b>${label}</b><small>${desc}</small></div>${icon('more',16)}</button>`).join('')}
    </div></div>`;
}
function leadReply(record) {
  if(!record.ok)return hint('暂时无法关联这条线索。请核对客户与园区信息，不会创建或覆盖商机。','amber','warn');
  return `<div class="lead-reply"><small>商机助手 A1 · 模拟匹配</small><b>找到可能相关的在跟商机</b>
      <p>OP-001　三园区门禁项目 · ACME</p><small>匹配依据为园区场景与读头需求。请核对归属后再继续。</small>
      <div class="actions">${btn('handoff','确认关联，分析需求','primary','note')+btn('dismiss','暂不关联')}</div></div>`;
}
function conversationList() {
  const stored=deskState.history.map((item,i)=>`<button data-act="conversation:${i}"><b>商机识别　${String(i+1).padStart(2,'0')}</b><small>${esc(item.text.slice(0,50))}</small></button>`).reverse().join('');
  return `<div class="conversations">${btn('newConversation','＋ 新建会话')}<small>本次演练</small>${stored||'<p>识别商机后，记录会暂存在这里。</p>'}
    <small>示例会话</small>
    ${[['园区门禁需求','240 个读头怎样分布？',11],['客户预算核对','折扣改为 5% 会超预算吗？',13],['方案依据','每台控制器能接几个读头？',12]].map(([t,d,n])=>`<button data-act="go:${n}"><b>${t}</b><small>${d}</small></button>`).join('')}
    </div>`;
}
function trialResult(rate) {
  const orig=price(),p=price(rate);
  if(!p.valid||!orig.valid)return hint((p.reason||orig.reason||'').includes('超过 10%')?'折扣超过 10%，属于输入校验错误，不能试算。':'折扣须为 0 至 10 之间的数字，最多两位小数。','amber','warn');
  const diff=p.total-orig.total;
  const change=(diff===0?'金额不变':(diff>0?'增加 ':'减少 ')+money(Math.abs(diff))+' 元');
  return `<div class="trial-summary">
    <div class="trial-number"><small>试算含税总额</small><strong>${yuan(p.total)}</strong>
    <p>与当前版本相比，${change}</p></div>
    ${p.reason?hint(p.reason,'amber','warn'):hint('预算内，余 '+money(p.remaining)+' 元 · '+(p.dual?'需技术、财务双审':'需技术审批'),'teal','tick')}
    <div class="scroll"><table class="amounts compact"><thead><tr><th>产品与服务</th><th>当前 ${esc(state.rate)}%</th><th>试算 ${esc(rate)}%</th><th>含税差额</th></tr></thead>
    <tbody>${p.rows.map((r,i)=>`<tr><td>${r.name}</td><td>${money(orig.rows[i].total)}</td><td>${money(r.total)}</td><td>${money(r.total-orig.rows[i].total)}</td></tr>`).join('')}</tbody></table></div>
    <div class="trial-actions"><small>${state.sent?'当前版本已锁定，修订后才能修改折扣。':'试算不修改报价，需手动确认后应用到草稿。'}</small>
    ${state.sent?go(4,'返回报价单',''):btn('applyRate','应用到报价草稿','primary','',Boolean(p.reason)||!diff)}</div>
  </div>`;
}
function calculator(){
  if(!ready())return lockedPage('智能报价助手','需求尚未确认','请先补齐数量和分布。',3);
  if(!price().valid)return lockedPage('智能报价助手','原报价折扣待核对','请先修正当前报价的折扣。',4);
  return `<div class="trial">${heading('智能报价助手','三园区门禁项目　 /　报价助手 A4　 /　模拟试算',go(4,'查看报价单',''))}
    <div class="trial-settings"><label for="compareRate">试算折扣</label>
      <div><input id="compareRate" inputmode="decimal" maxlength="5" value="${esc(deskState.comparison)}" aria-label="试算折扣">%</div>
      ${['5','8','10'].map(x=>btn('compare:'+x,x+'%')).join('')}<span>预算　¥ 360,000.00</span>
    </div>
    <div id="trialResult">${trialResult(deskState.comparison)}</div></div>`;
}
scenes[9]=intelligent;
scenes[13]=calculator;

function contextData(){
  const ctx=window.opsContext?.()||{};
  const out=state.role===5;
  return ({
    1:['当前身份能看到什么？',people[state.role][1]+' · '+people[state.role][2],
      out?'当前租户没有可见记录。未授权时不显示对象详情。':['限本人销售机会，不能批准本人的申请。','仅处理受派的技术核对与审批。','只核对受派版本，无权直接改价。','可以提出知识变更，不能审核自己的申请。','独立审核知识申请，无权直接读取客户交易。'][state.role],
      '模拟访问','inspect'],
    2:['这笔商机下一步做什么？',statusText(),!ready()?'补齐各园区的读头数并确认需求。':state.rejected?'根据驳回理由创建新修订，原审批不继承。':state.packed?'样例包已生成，取件前需复核权限。':approved()?'审批已完成，等待销售申请交付。':state.sent?'查看各岗位的审批进度，等待人工决定。':'核对选型、折扣与预算，确认后再送审。','查看下一步','go:'+(!ready()?3:approved()?7:state.sent?6:4)],
    3:['为什么要分别填写园区数量？','控制器按园区独立配置','每台最多接入 20 个读头。仅有总数不能假定三处均分。','查看选型依据','sources'],
    5:['两版报价相差多少？','含税总额减少 7,684.00 元','C06 样例中折扣从 8% 调整为 10%，行项数量未变。新版本需要重新审批。','查看试算','go:13'],
    6:['谁可以提交决定？','仅当前受派人','技术核对方案和容量，财务复核折扣。助手只能解释依据，不能代替任何人审批。','查看审批规则','aboutApproval'],
    7:['现在能取件吗？',!approved()?'尚未满足交付条件':state.revoked?'取件权限已撤销':state.packed?'样例包可模拟取件':'尚未申请交付包','审批通过后，由销售单独申请。交付包不包含内部审批意见。','查看审批记录','go:6'],
    8:['如何从客户消息开始？','先核对商机，再提取需求','把客户原话交给商机助手，核对推荐的关联对象后继续。','打开智能工作台','go:9'],
    10:['这次协作进行到哪一步？','当前状态 · '+ctx.runStatus,'助手之间传递结构化草稿。出现异常时可以暂停、重试或转交人工，审批仍由受派人决定。','查看运行样例','go:15'],
    11:['哪些信息不能推测？','园区分布需要客户确认','原话缺失、数量冲突或预算不明时，需要先澄清再报价。选择字段可定位对应原文。','查看已确认需求','go:3'],
    12:['怎样核对方案来源？','按发布版本逐项核对','核对 D1@2 中的容量限制及 D2@1 中的平台授权。资料失效时先恢复依据，再确认方案。','查看知识库','go:14'],
    14:['撤销依赖会移除平台吗？',ctx.knowledge+' · 仍需保留平台','移除控制器到平台的依赖边只意味着关系未知。客户明确要求统一平台，这项需求仍有效。','查看知识变更','ops-kb:2'],
    15:['怎样定位一次异常？',ctx.trace+' · 模拟记录','按运行编号检查工具耗时、调用结果和转人工节点。费用为本地估算，不产生真实账单。','打开协作中心','go:10']
  })[page];
}
function response(rate) {
  if(!ready()||!price().valid)return hint('当前需求或折扣尚未确认，暂不执行报价试算。','amber','warn');
  const p=price(rate);
  if(!p.valid)return hint((p.reason||'').includes('超过 10%')?'折扣超过 10%，属于输入校验错误，禁止试算。':'请给出明确的折扣百分比，例如 5%。','amber','warn');
  const conclusion=p.remaining<0?'会超出预算 '+money(-p.remaining).replace(/\.00$/,'')+' 元。':'预算内，余 '+money(p.remaining).replace(/\.00$/,'')+' 元。';
  return `<div class="answer">
    <small>${icon('calc',17)} 已调用报价试算</small><h3>${conclusion}</h3>
    <div class="facts">${line('当前报价 · '+esc(state.rate)+'%',money(price().total))+line('试算报价 · '+esc(rate)+'%',money(p.total))+line('客户预算','360,000.00')}</div>
    <p>${p.reason&&!price().reason?'建议保留 '+esc(state.rate)+'% 折扣，原报价未修改。':'本次仅供比较，原报价未修改。'}</p>
    ${btn('math:'+rate,'查看计算依据 '+icon('link',16),'text','file')}
    </div>`;
}
function sideLog(){
  const isCalc=[4,13].includes(page);
  const data=contextData();
  const rows=isCalc?['读取报价 V'+state.version,'核对价表 PL-01 和 13% 税率','逐行计算税额与含税金额','比对客户预算，保留原报价']:[sideNames[page]+' · '+names[page],data?.[1]||'演练记录','未自动写入业务系统'];
  if(isCalc&&(!ready()||!price().valid))return hint('需求或原报价不完整，试算尚未开始。','amber','clock');
  return `<div class="log"><small>本地模拟 · 本页演练</small>${rows.map((r,i)=>`<div>${icon('tick',16)}${r}</div>`).join('')}
    ${page===1?'':go(15,'更多运行样例','text')}</div>`;
}
function assistantBody(){
  if(page===9)return conversationList();
  if(sideTab==='log')return sideLog();
  if(page===4||page===13){
    const rate=page===4?'5':deskState.comparison;
    const base=`<div class="question">折扣改成 ${esc(rate)}%，还能控制在预算内吗？</div>${response(rate)}`;
    return base+deskState.messages.map(({text,rate,answer})=>`<div class="question">${esc(text)}</div>${rate?response(rate):'<p>'+esc(answer)+'</p>'}`).join('');
  }
  const [question,title,description,label,act]=contextData();
  return `<div class="question">${question}</div><div class="answer"><small>${icon('book',16)} 样例说明</small><h3>${title}</h3><p>${description}</p>${btn(act,label+icon('link',15),'text')}</div>`;
}
function assistantPanel(){
  const quote=[4,13].includes(page);
  const form=`<div class="composer">
    <textarea id="ask" maxlength="300" rows="2" aria-label="询问报价助手" placeholder="继续询问这份报价…">${esc(deskState.draftQuestion)}</textarea>
    <div class="between">${tool('attach','引用需求原文','clip')+tool('ask','发送问题','up')}</div></div>`;
  return `<div class="assistant-top"><h2>${plane(26)} ${sideNames[page]}</h2>${tool('hideAside','收起助手','close')}</div>
    ${page===9?'':`<div class="subtabs">${btn('tab:chat',quote?'对话':'工作提示',sideTab==='chat'?'current':'')+btn('tab:log','执行记录',sideTab==='log'?'current':'')}</div>`}
    <div class="thread" aria-live="polite">${assistantBody()}</div>
    ${quote&&sideTab==='chat'?form:page===9?'':`<div class="helper-bottom">${go(9,'进入智能工作台','text')}</div>`}`;
}
function updateAssistant(scrollEnd=false) {
  $('#assistantPane').innerHTML=assistantPanel();
  if(scrollEnd)$('.thread').scrollTop=$('.thread').scrollHeight;
}
function afterRender(){
  if(!compact.matches&&panelOpen&&deskState.messages.length&&[4,13].includes(page)&&sideTab==='chat'){
    $('.thread').scrollTop=$('.thread').scrollHeight;
  }
}
function askQuote(){
  const text=$('#ask').value.trim();
  if(!text){$('#ask').focus();return notify('请输入折扣百分比或询问报价依据。');}
  const value=text.match(/(?<![\d.\-])(\d{1,2}(?:\.\d{1,2})?)\s*[%％]/)?.[1];
  let answer='';
  if(!value){
    if(/依据|税|计价/.test(text)) answer='PL-01 价表按行应用折扣，折后未税金额乘以 13% 后逐行四舍五入到分。';
    else if(/审批|审核/.test(text)) answer='技术必审，超过 5% 需加财务，超预算或超过 10% 不得送审。';
    else if(/数量|控制器|读头/.test(text)&&ready()) answer='各园区独立按 20 个读头配一台控制器，本方案合计 '+price().rows[1].qty+' 台。';
    else answer='本地助手可比较折扣或解释计价依据。请试试“折扣改成 10% 呢？”';
  }
  deskState.messages.push({text,rate:value,answer});
  deskState.draftQuestion='';updateAssistant(true);$('#ask').focus();
}
function searchResults(term='') {
  const list=names.map((name,n)=>n&&[name,navLabels[n],id(n)].join(' ').toLowerCase().includes(term.toLowerCase())?
    btn('go:'+n,id(n)+'　'+name,'text',navIcons[n]):'').join('');
  return list||'<p>没有匹配的页面。</p>';
}
function deskAction(action,arg) {
  const n=Number(arg);
  const ds=deskState;
  switch(action){
    case 'search':
      pop('查找工作区','<input id="findPage" aria-label="搜索页面" placeholder="页面名称或编号"><div class="results">'+searchResults()+'</div>');
      return $('#findPage').focus();
    case 'settings':return pop('演练设置',btn('theme','切换明暗主题','','sun')+btn('reset','重置当前演练','','reset')+btn('about','载入审批样例','','layers'));
    case 'aside': return toggleAside(!panelOpen);
    case 'hideAside': return toggleAside(false);
    case 'tab': sideTab=arg;return updateAssistant();
    case 'traceList': toggleAside(true);return $('.conversations button').focus();
    case 'rates': $('#preset').hidden=!$('#preset').hidden;return;
    case 'tax': return pop('税率依据',line('冻结价表','PL-01')+line('样例增值税率','13%')+hint('每行按折后未税金额计算税额，四舍五入到分。演练税率固定。'));
    case 'quotePreview': {
      if(!ready()||!price().valid)return;
      const p=price();
      return pop('报价预览 · V'+state.version,line('ACME','OP-001')+p.rows.map(row=>line(row.name+' × '+row.qty,yuan(row.total))).join('')+line('含税合计',yuan(p.total),'rule')+hint('仅供核对，不生成正式文件。'));
    }
    case 'catalog':
      return pop('产品目录 · PL-01',products.map(([name,sku,cost],i)=>line(itemName(i,{name,sku}),yuan(cost*100))).join('')+hint('样例目录中的四个行项已全部选用。数量由需求与产品容量决定，不重复添加。'),'go:3','核对需求');
    case 'attach':return pop('引用客户原话','<p>'+esc(state.analysisRequest||demoMessage)+'</p>','useText','插入问题');
    case 'useText':ds.draftQuestion='按客户要求，'+(state.analysisRequest||(state.missing?demoMessage.replace('各园区 80 个，',''):demoMessage))+' 请核对控制器数量。';modal.close();updateAssistant();return $('#ask').focus();
    case 'ask':return askQuote();
    case 'math':{
      const p=price(arg);if(!p.valid||!ready())return;
      return pop('计算依据 · PL-01',line('试算折扣',esc(arg)+'%')+line('折后未税金额',yuan(p.net))+line('逐行税额合计',yuan(p.tax))+line('含税总额',yuan(p.total),'rule')+hint('税率为 13%，逐行计算并四舍五入到分。'),'detail:'+arg,'对比行项');
    }
    case 'detail':ds.comparison=arg;return move(13);
    case 'compare':ds.comparison=arg;return redraw();
    case 'applyRate':{
      const p=price(ds.comparison);
      if(!ready()||p.reason||state.sent)return;
      return pop('应用试算折扣？',line('当前折扣',esc(state.rate)+'%')+line('试算折扣',esc(ds.comparison)+'%')+line('变更后含税金额',yuan(p.total))+hint('只更新未提交的草稿，不会发起审批。'),'doApply','确认更新');
    }
    case 'doApply':
      if(!state.sent&&ready()&&!price(ds.comparison).reason){state.rate=ds.comparison;ds.messages=[];move(4);notify('已更新报价草稿');}
      return;
    case 'exampleText':
      ds.draft=demoMessage.replace('各园区 80 个，','');ds.active=-1;redraw();return $('#intake').focus();
    case 'newConversation':
      ds.active=-1;ds.draft='';if(compact.matches)toggleAside(false);redraw();return $('#intake').focus();
    case 'conversation':
      ds.active=n;ds.draft=ds.history[n].text;if(compact.matches)toggleAside(false);return redraw();
    case 'lead':{
      const text=ds.draft.trim();
      if(!text)return notify('请先输入客户需求。');
      ds.history.unshift({text,ok:/园区/.test(text)&&/门禁|读头/.test(text)});
      ds.active=0;redraw();return $('#leadResult').scrollIntoView({block:'nearest'});
    }
    case 'dismiss':ds.active=-1;return redraw();
    case 'handoff':
      if(ds.history[ds.active]?.ok){window.loadAnalysis(ds.history[ds.active].text);move(11);}
      return;
  }
}
document.addEventListener('input',e=>{
  const v=e.target.value;
  switch(e.target.id) {
    case 'ask':deskState.draftQuestion=v;break;
    case 'intake':deskState.draft=v;deskState.active=-1;$('#leadResult').innerHTML='';break;
    case 'findPage':$('.results').innerHTML=searchResults(v.trim());break;
    case 'compareRate':
      deskState.comparison=v;
      $('#trialResult').innerHTML=trialResult(v);
      updateAssistant();break;
  }
});
document.addEventListener('click',e=>{
  if($('#preset')&&!e.target.closest('.rate-group'))$('#preset').hidden=true;
});
document.addEventListener('keydown',e=>{
  if(e.key==='Escape'){
    if($('#preset'))$('#preset').hidden=true;
    if(compact.matches&&!modal.open)toggleAside(false);
  }
  if(e.isComposing||modal.open)return;
  if(e.key==='Enter'&&e.target.id==='ask'&&!e.shiftKey){e.preventDefault();askQuote();}
  if(e.key.toLowerCase()==='k'&&(e.ctrlKey||e.metaKey)){e.preventDefault();deskAction('search');}
});
