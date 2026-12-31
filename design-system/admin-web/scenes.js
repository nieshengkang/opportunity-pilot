'use strict';
const entries = ['录入线索','提取需求','澄清并确认','匹配产品','起草方案','编制报价','修订与比较','送审与反馈','生成交付包','申请本体变更'];
const matrix = [
  ['本人商机'], ['发起提取'], ['确认','核对技术'], ['','选型'], ['查看','起草'],
  ['核价'], ['修订','','查看差异'], ['送审','技术审批','财务审批'], ['申请取件'], ['','','','提交变更','独立审核']
];
function access() {
  const r=state.role, outside=r===5;
  const roles=people.map(([name,role,id],i)=>`<button class="person ${r===i?'chosen':''}" data-act="role:${i}" aria-pressed="${r===i}">${avatar(i)}<span><b>${role}</b><small>${name} · ${id}</small></span>${icon('more',15)}</button>`).join('');
  const rows=entries.map((s,i)=>`<tr><td><span class="mono">E${String(i+1).padStart(2,'0')}</span> ${s}</td>${people.slice(0,5).map((p,k)=>`<td class="${r===k?'selected':''}">${matrix[i][k]?'<span class="permitted">'+matrix[i][k]+'</span>':'<span class="dash">—</span>'}</td>`).join('')}</tr>`).join('');
  const detail=outside?`<div class="empty">${square('lock','gray')}<h2>暂无可见商机</h2><p>当前租户 t_other · 0 条记录</p>${btn('role:0','返回演示租户')}</div>`:
    `<div class="scroll"><table class="matrix"><thead><tr><th>业务入口</th>${people.slice(0,5).map((p,k)=>`<th class="${r===k?'selected':''}">${p[1]}</th>`).join('')}</tr></thead><tbody>${rows}</tbody></table></div>
    <div class="footnote">${icon('role',16)} ${['销售仅操作本人商机，不能批准自己的申请。','仅处理受派的技术事项，不能代替财务审批。','仅处理受派的财务事项，可以看差异，不能改价。','可提出知识变更，不能审核自己的申请。','独立审核知识变更，不自动取得客户资料权限。'][r]}</div>`;
  return heading('角色与权限','切换演示身份，查看各岗位的操作范围。',btn('inspect','模拟访问','primary','eye'))+
    `<div class="split roles"><section class="panel">${head('演示身份',mark('6 人','gray'))}<div class="people">${roles}</div></section>
    <section class="panel">${head(outside?'商机列表':'岗位权限矩阵',mark(outside?'t_other':'t_demo','blue'))}${detail}</section></div>`;
}
function overview() {
  const p=price(),s=state.stage;
  const data=[
    ['客户需求',['原始需求 · m-001','三个园区 · 240 个读头','统一平台与安装调试'],'核对需求',3],
    ['方案依据',['门禁系统 · 全新部署','每台控制器接入上限 20 个读头','统一平台与安装调试各计一次'],'查看选型依据',4],
    ['报价明细',['冻结价表 · PL-01','按行计税 · 13%','审批方式 · '+(p.dual?'技术与财务双审':'技术审核')],'查看报价',4],
    ['会签进度',['当前版本 · V'+state.version,'技术审核 · '+decision(0),'财务审核 · '+decision(1)],'查看审批',6],
    ['交付登记',['申请人 · 林知远','报价、方案、引用与文件清单','交付包 · '+Number(state.packed)+' 份'],'查看交付',7]
  ][s];
  const step=state.packed?5:approved()?4:state.sent?3:ready()?2:0;
  return heading('三园区门禁项目 '+mark(statusText(),state.rejected?'red':'blue'),'ACME　 /　OP-001　 /　负责人 林知远',go(3,'查看需求','')+go(4,'进入报价'))+
    `<section class="panel stats">${[
      ['card','含税预算','360,000.00','blue'],['calc','当前含税报价',ready()&&p.valid?money(p.total):'待核算','violet'],
      ['layers',p.remaining<0?'超出预算':'预算余量',ready()&&p.valid?money(Math.abs(p.remaining)):'待核算',p.remaining<0?'red':'teal']
    ].map(([i,t,m,c])=>`<div>${square(i,c)}<div><small>${t} · 元</small><strong class="number ${i==='layers'?c:''}">${m}</strong></div></div>`).join('')}</section>
    <section class="panel"><div class="panel-head"><h2>商机进程</h2>${mark('报价 V'+state.version,'gray')}</div>
    <div class="steps">${stages.map((n,i)=>`<button aria-pressed="${i===s}" data-act="stage:${i}" class="${s===i?'chosen':''}"><i class="${i<step?'teal':i===step?'blue':'gray'}">${i<step?icon('tick',17):i+1}</i><span>${n}<small>${i<step?'已完成':i===step?statusText():'未开始'}</small></span></button>`).join('')}</div></section>
    <div class="split"><section class="panel">${head(data[0],mark(stages[s]))}
    <div class="pad detail-list">${data[1].map((v,i)=>`<div>${icon(['file','layers','role'][i])}${v}</div>`).join('')}</div>
    <div class="footer">${go(data[3],data[2],'text')}</div></section>
    <section class="panel">${head('项目档案',icon('bag'))}<div class="pad lines">${line('客户','ACME')+line('项目类型','门禁系统 · 新装')+line('需求来源','客户消息 m-001')+line('知识版本','K1')+line('币种','CNY · 人民币')}</div></section></div>`;
}
function demandHint() {
  const missing=state.sites.findIndex(x=>!x);
  const count=state.sites.reduce((s,v)=>s+(Number(v)||0),0);
  if(missing>=0) return hint('请补充园区 '+ 'ABC'[missing]+' 的读头数量。分布未确认前不能报价。','amber','warn');
  if(!requirementsOK()) return hint('每个园区须填正整数，三个园区合计须为 240 个。当前合计 '+count+' 个。','red','warn');
  return hint('已核对 240 个读头，按园区分别计算，共需 '+price().rows[1].qty+' 台控制器。','teal','tick');
}
function demand() {
  const orig=state.missing?'':'，各园区 80 个';
  const locked=state.sent;
  return heading('需求确认',project(),btn('missing',state.missing?'恢复完整样例':'模拟缺项','','reset',locked)+
    (locked?btn('revise','创建修订','primary','edit'):btn('confirm','确认并查看选型','primary','tick',!requirementsOK())))+
    `<div class="split"><div class="stack"><section class="panel">${head('项目需求',mark('全新部署','blue'))}
    <div class="pad form-grid">${[['客户名称','ACME'],['项目名称','三园区门禁项目'],['含税预算（元）','360,000.00'],['读头总数（个）','240']].map(([a,b])=>`<div><small>${a}</small><b>${b}</b></div>`).join('')}</div>
    <div class="extras">${mark(icon('tick',14)+'统一管理平台','teal')}${mark(icon('tick',14)+'安装调试','teal')}</div></section>
    <section class="panel">${head('园区分布','<small>单位 · 个</small>')}
    <div class="pad"><div class="sites">${state.sites.map((v,i)=>`<label for="site${i}">${icon('building',17)}园区 ${'ABC'[i]}<input id="site${i}" type="text" inputmode="numeric" maxlength="3" value="${esc(v)}" placeholder="待补充" ${locked?'readonly':''} aria-invalid="${!v}" required></label>`).join('')}</div>
    <div id="demandHint" aria-live="polite">${demandHint()}</div></div></section></div>
    <div class="stack"><section class="panel">${head('客户原话',mark('m-001','gray'))}<div class="pad">
    <blockquote>三个园区共装 <em>240 个读头</em>${orig}，预算 <em>36 万元含税</em>。全新部署，需要统一平台和安装服务，申请打九二折。</blockquote>
    <div class="footnote">${icon('lock',15)} 原始消息只读</div></div></section>
    <section class="panel">${head('选型依据',icon('book'))}<div class="pad stack"><p>控制器容量为每台 20 个读头。各园区独立向上取整，不跨园区借用余量。</p>
    ${btn('sources','D1@2 · 第 4 页第 2 段','text','file')}</div></section></div></div>`;
}
function pricingBody(){
  const p=price();
  const calc=(x)=>p.valid?money(x):'—';
  const rows=p.rows.map((r,i)=>`<tr><td><div class="item">${square(['card','box','layers','task'][i],['blue','teal','violet','amber'][i])}<div><b>${r.name}</b><small>${r.sku}</small></div></div></td><td>${r.qty}</td><td>${money(r.each*100)}</td><td>${calc(r.tax)}</td><td><b>${calc(r.total)}</b></td></tr>`).join('');
  return `<div class="split pricing"><div class="stack"><section class="panel">${head('选型清单',btn('sources','选型依据','text','book'))}
    <div class="scroll"><table class="amounts"><thead><tr><th>产品 / 服务</th><th>数量</th><th>未税单价</th><th>税额</th><th>含税小计</th></tr></thead><tbody>${rows}</tbody></table></div>
    <div class="footnote">${icon('layers',16)} 价表 PL-01　 ·　税率 13%　 ·　人民币（元）</div></section>
    ${hint('控制器分园区配置　'+state.sites.map((x,i)=>'ABC'[i]+' 区 '+Math.ceil(Number(x)/20)+' 台').join('　/　'),'blue','building')}</div>
    <section class="panel summary"><div class="total"><small>含税报价（CNY）</small><strong>${p.valid?yuan(p.total):'待核算'}</strong><span>${p.valid?(p.remaining<0?'超出预算 ':'预算余量 ')+yuan(Math.abs(p.remaining)):'请检查折扣'}</span></div>
    <div class="pad lines">${line('未税原价',money(p.base))+line('折扣减免',p.valid?'− '+money(p.base-p.net):'—')+line('折后未税',calc(p.net))+line('税额合计',calc(p.tax))+line('审批要求',p.valid?(p.dual?'技术 + 财务':'技术'):'待核算','rule')}
    ${p.reason?hint(p.reason,'red','warn'):state.sent?hint(statusText(),'blue','clock'):hint('符合预算和折扣要求','teal','tick')}
    ${state.sent?go(6,'查看审批'):btn('submit','提交审批','primary','task',Boolean(p.reason))}</div></section></div>`;
}
function pricing() {
  if(!ready()) return lockedPage('方案报价','需求尚未确认','请核对三个园区的数量后再进行计算。',3);
  return heading('方案报价 '+mark('V'+state.version+' · '+statusText()),project(),go(5,'比较版本','')+(state.sent?btn('revise','创建修订','','edit'):''))+
    `<section class="panel bar"><div><b>申请折扣</b><small>上限 10%</small></div><div class="seg">${['5','8','10'].map(x=>btn('rate:'+x,x+'%',Number(state.rate)===+x?'chosen':'','',state.sent)).join('')}</div>
    <label class="rate"><input aria-label="自定义折扣" id="rate" inputmode="decimal" maxlength="5" value="${esc(state.rate)}" ${state.sent?'readonly':''}>%</label><span class="push">含税预算　<b>¥ 360,000.00</b></span></section>
    <div id="priceBody">${pricingBody()}</div>`;
}
function lockedPage(title,msg,explain,target){
  return heading(title,project())+`<section class="panel empty">${square('lock','amber')}<h2>${msg}</h2><p>${explain}</p>${go(target,'前往'+names[target])}${page===6||page===7?btn('loadDemo:'+page,page===6?'载入待审样例':'载入已批准样例','text'):''}</section>`;
}
function historyView(){
  const prev=price('8',['80','80','80']),next=price('10',['80','80','80']);
  return heading('版本比较 '+mark('冲突演练','amber'),'OP-001　 /　独立样例 C06　 /　原始报价与最新修订',btn('stale','模拟旧版回调','','clock')+btn('restore','以旧版创建草稿','primary','branch'))+
    `<div class="warning">${hint('V1 已被新版本替代。旧审批不可沿用，恢复内容会另建草稿，不会覆盖 V2。','amber','warn')}</div>
    <div class="compare"><section class="panel pad"><div class="between"><b>V1　原始报价</b>${mark('只读','gray')}</div><strong class="number">${yuan(prev.total)}</strong><small>折扣 8%　·　原审批已失效</small></section>
    <div class="delta">${icon('arrow',20)}<b>−7,684.00</b></div>
    <section class="panel pad current"><div class="between"><b>V2　最新报价</b>${mark('审批中')}</div><strong class="number">${yuan(next.total)}</strong><small>折扣 10%　·　技术、财务待审</small></section></div>
    <section class="panel">${head('行项差异','<small>含税金额 · 元</small>')}<div class="scroll"><table class="amounts compact"><thead><tr><th>产品 / 服务</th><th>数量</th><th>V1 · 8%</th><th>V2 · 10%</th><th>金额变化</th></tr></thead><tbody>${prev.rows.map((r,i)=>`<tr><td>${r.name}</td><td>${r.qty}</td><td>${money(r.total)}</td><td>${money(next.rows[i].total)}</td><td class="saving">−${money(r.total-next.rows[i].total)}</td></tr>`).join('')}</tbody></table></div></section>`;
}
function decision(i) {
  if(i===1&&!price().dual)return '无需审核';
  if(!state.sent)return '未提交';
  if(state.reviews[i])return '已同意';
  if(state.rejected)return state.actor===i?'已驳回':'已关闭';
  return '待处理';
}
function review() {
  if(!state.sent)return lockedPage('审批待办','当前没有待办','请先确认报价并由销售提交审批。',ready()?4:3);
  const p=price(), a=state.actor, closed=!!state.rejected||approved();
  const roles=p.dual?['技术审核','财务审核']:['技术审核'];
  const tech=a===0;
  const roleButtons=roles.map((r,i)=>`<button class="reviewer ${a===i?'chosen':''}" data-act="actor:${i}" aria-pressed="${a===i}" ${state.rejected?'disabled':''}>${avatar(i+1)}<div><b>${r}</b><small>${people[i+1][0]} · ${people[i+1][2]}</small></div>${mark(decision(i),state.reviews[i]?'teal':state.rejected?'red':'amber')}</button>`).join('');
  const details=tech?[
    ['园区配置',state.sites.join(' / ')+' 个读头'],['控制器容量','20 个读头 / 台，共 '+p.rows[1].qty+' 台'],['部署范围','统一平台 1 套，安装调试 1 项']
  ]:[['含税预算','¥ 360,000.00'],['折扣 / 折后未税',state.rate+'%　/　'+yuan(p.net)],['税额 / 预算余量',yuan(p.tax)+'　/　'+yuan(p.remaining)]];
  return heading('审批待办 '+mark('V'+state.version,'gray'),project(),btn('aboutApproval','审批规则','','info'))+
    `<div class="split review"><div class="stack"><section class="panel">${head('会签岗位',mark(state.reviews.filter(Boolean).length+' / '+roles.length))}<div class="people">${roleButtons}</div>
    <div class="footnote">${icon('user',16)} 选择岗位切换评审视角</div></section>
    <section class="panel">${head('申请信息')}<div class="pad lines">${line('申请人','林知远 · 销售')+line('报价版本','V'+state.version)+line('当前状态',statusText())}</div></section></div>
    <section class="panel review-body">${head(roles[a],mark(decision(a),state.reviews[a]?'teal':state.rejected?'red':'amber'))}
    <div class="pad stack"><div class="well"><div><small>含税金额（元）</small><strong class="number">${money(p.total)}</strong></div><div><small>折扣</small><strong class="number">${state.rate}%</strong></div></div>
    <div class="lines">${details.map(([t,v])=>line(t,v)).join('')}</div>
    ${tech?btn('sources','核对技术依据','text','book'):btn('aboutApproval','核对审批阈值','text','role')}
    ${state.rejected?hint('本轮已关闭。驳回理由　'+esc(state.rejected),'red','warn'):approved()?hint('所有岗位已同意。切换到销售视角后才可申请交付。','teal','tick'):hint(state.reviews[a]?'已记录本人的决定，等待另一岗位审批。':'本次决定仅对当前报价版本和本人的受派任务有效。')}</div>
    <div class="footer">${closed?(approved()?go(7,'切换销售并查看交付'):btn('revise','交由销售修订','primary','edit')):state.reviews[a]?btn('actor:'+(1-a),'切换到'+roles[1-a],'primary','user'):btn('reject','驳回','danger')+btn('approve','同意'+roles[a],'primary','tick')}</div></section></div>`;
}
const documents=[
  ['file','HTML','报价单','按行列出产品、税费与含税金额','blue'],
  ['layers','HTML','实施方案','分园区部署和产品配置','violet'],
  ['book','CSV','引用清单','来源定位与知识版本','teal'],
  ['note','JSON','文件清单','文件名称及版本信息','amber']
];
function delivery(){
  if(!approved())return lockedPage('交付中心','当前版本不可交付',state.rejected?'申请已驳回，请创建新版本。':'必须完成本版本全部必审岗位的审批。',state.sent?6:4);
  return heading('交付中心 '+mark('V'+state.version+' · 已批准','teal'),project(),btn('revoke',state.revoked?'恢复取件权限':'模拟撤权','','lock'))+
  `<div class="split delivery"><section class="panel">${head('交付内容',mark('4 个文件','gray'))}
  <div class="doc-list">${documents.map(([ico,ext,name,desc,c],i)=>`<div>${square(ico,c)}<div><b>${name}</b><small>${desc}</small></div>${mark(ext,'gray')}${btn('preview:'+i,'查看','text','eye',state.revoked)}</div>`).join('')}</div>
  <div class="footnote">${icon('role',16)} 不含内部审批备注、身份凭据或客户原话</div></section>
  <section class="panel summary"><div class="package">${packageArt()}<h2>${state.packed?'样例包已生成':'待申请交付'}</h2><small>当前版本 · ${Number(state.packed)} 份交付包</small></div>
  <div class="pad lines">${line('批准金额',yuan(price().total))+line('报价版本','V'+state.version)+line('申请人','林知远 · 销售')}
  ${state.revoked?hint('当前取件权限已撤销。','red','lock'):hint('仅演练申请与取件，不生成真实文件。','blue','info')}
  ${btn(state.packed?'take':'pack',state.packed?'模拟下载':'申请交付包','primary',state.packed?'save':'box',state.revoked)}</div></section></div>`;
}
function packageArt(){
  return `<svg aria-hidden="true" viewBox="0 0 180 100" width="176" height="98"><ellipse cx="90" cy="89" rx="67" ry="7" fill="#adc6ff" opacity=".4"/><path fill="#3766e7" d="M37 33h41l11 9h54v42H37Z"/><g transform="rotate(-8 90 44)"><rect x="58" y="9" width="66" height="70" rx="5" fill="#fff" stroke="#abc2ff"/><path d="M67 22h29m-29 8h46M67 38h36" stroke="#759eff" stroke-width="4"/></g><path d="M34 45h112l-10 40H44Z" fill="#74a5ff"/><path d="M43 85 145 45l-9 40Z" fill="#5588fa"/><circle cx="130" cy="66" r="17" fill="#05a37f" stroke="white" stroke-width="3"/><path d="m122 65 6 6 10-11" fill="none" stroke="white" stroke-width="3"/></svg>`;
}
const targets=[2,3,3,4,4,4,5,6,7,1];
const purposes=['仅承接本人商机','保留原始消息','缺项不报价','分园区核算容量','核对资料版本','检查折扣与税费','旧版不可提交','仅决定受派事项','销售单独申请','提交与审核分离'];
function workbench(){
  const count=state.checked.length,p=price();
  return heading('销售工作台','体验十个业务入口，记录本次原型走查进度。',btn('outside','演练跨租户隔离','','role')+go(2,'打开商机'))+
    `<div class="overview-grid"><section class="panel hero"><div><span>ACME　 /　OP-001</span><h2>三园区门禁项目</h2><p>${statusText()}　 ·　${ready()&&p.valid?'含税 '+yuan(p.total):'需求待核对'}</p></div>${campus()}</section>
    <section class="panel ring-panel"><div class="ring" style="--percent:${count*10}%"><b>${count}<small>/10</small></b></div><div><h2>原型走查</h2><p>实际运行验收待 T55</p></div></section></div>
    <section class="panel"><div class="panel-head"><h2>业务入口</h2><div class="seg">${btn('filter:all','全部',state.filter==='all'?'chosen':'')}${btn('filter:todo','未走查',state.filter==='todo'?'chosen':'')}</div></div>
    <div class="checks">${entries.map((entry,i)=>state.filter==='todo'&&state.checked.includes(i)?'':`<div><button class="check ${state.checked.includes(i)?'done':''}" aria-label="标记${entry}" aria-pressed="${state.checked.includes(i)}" data-act="check:${i}">${icon('tick',14)}</button><button class="check-link" data-act="visit:${i}"><span class="mono">E${String(i+1).padStart(2,'0')}</span><b>${entry}</b><small>${purposes[i]}</small>${icon('more',15)}</button></div>`).join('')||'<p class="pad">本次原型走查已记录完毕。产品实测仍待执行。</p>'}</div>
    <div class="footnote">${icon('info',16)} 勾选只在本页保存，刷新后清空，不更改研发台账。</div></section>`;
}
function campus() {
  return `<svg aria-hidden="true" viewBox="0 0 330 145"><path d="M3 111 169 31 327 104 174 179Z" stroke="#729afe" fill="#3f65c8" stroke-width="2"/>
  ${[[85,88,35],[144,78,64],[203,82,45],[152,122,35],[255,114,27]].map(([x,y,h])=>`<g transform="translate(${x},${y})"><path fill="#9bcbff" d="M-29 -${h}l29 14v${h}l-29-14Z"/><path fill="#6088ef" d="M0 -${h-14}l29-14v${h}L0 14Z"/><path fill="#e6f3ff" d="M-29 -${h}l29-14 29 14-29 14Z"/>${Array.from({length:Math.floor(h/10)},(_,i)=>`<path stroke="#335fc5" stroke-width="3" d="M-23 -${h-9-10*i}l17 8m12 0 17-8"/>`).join('')}</g>`).join('')}</svg>`;
}
const scenes=[null,access,overview,demand,pricing,historyView,review,delivery,workbench];
