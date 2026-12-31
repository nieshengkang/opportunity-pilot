'use strict';
// Fifteen review entry points share one in-memory prototype. No credentials or API calls.
const $ = s => document.querySelector(s);
const names = ["","角色与权限","商机概览","需求确认","方案报价","版本比较","审批待办","交付中心","销售工作台","智能工作台","多 Agent 协作","智能需求分析","智能方案生成","智能报价助手","企业知识库","运行与评测"];
const glyphs = {
  search:'M17 17l5 5M10.5 3a7.5 7.5 0 1 0 .001 15A7.5 7.5 0 0 0 10.5 3',
  history:'M3 4v6h6M4 10a9 9 0 1 1 1 8 M12 7v5l3 2',
  sidebar:'M3 4h18v16H3Z M14 4v16 M6 8h4m-4 4h2',
  up:'M12 21V4M5 11l7-7 7 7', link:'M6 18 18 6 M7 6h11v11',
  clip:'M9 13l6-6a2 2 0 0 1 3 3l-8 8a4 4 0 0 1-6-6l8-8a6 6 0 0 1 9 9L13 21',
  gear:'M10 2h4l1 3 3 1 3-.4 1.4 3.7-2.3 2.7 2.3 2.7L21 18.4l-3-.4-3 1-1 3h-4l-1-3-3-1-3 .4-1.4-3.7L4 12 1.6 9.3 3 5.6 6 6l3-1Z M12 9a3 3 0 1 0 .001 6A3 3 0 0 0 12 9',
  chat:'M5 4h14q2 0 2 2v10q0 2-2 2h-8l-6 4v-4q-2 0-2-2V6q0-2 2-2Z M7 9h10 M7 13h6',
  chart:'M3 3v18h18 M8 16v-5m5 5V5m5 11V8',
  ticket:'M3 5h18v5a2 2 0 0 0 0 4v5H3v-5a2 2 0 0 0 0-4Z M9 9h6 M9 13h4',
  role:'M12 2 4 5v6c0 5 4 9 8 11 4-2 8-6 8-11V5Z M8.5 11.5l2.5 2.4 4.5-4.8',
  bag:'M4 7h16q2 0 2 2v10q0 2-2 2H4q-2 0-2-2V9q0-2 2-2 M8 7V4q0-1 1-1h6q1 0 1 1v3 M2 11q10 5 20 0 M12 12v4',
  note:'M7 4H4v18h16V4h-3 M8 2h8v5H8Z M8 12h8 M8 16h6',
  calc:'M5 2h14v20H5Z M8.5 6H16v3H8.5Z M9 13h.4m5.2 0h.4M9 17h.4m5.2 0h.4',
  branch:'M6 8v8m0-1Q18 15 18 8 M6 2a3 3 0 1 0 .001 6A3 3 0 1 0 6 2 M6 16a3 3 0 1 0 .001 6A3 3 0 1 0 6 16 M18 2a3 3 0 1 0 .001 6A3 3 0 1 0 18 2',
  task:'M20 11v9H4V4h11 M9 10l4 4 9-10',
  box:'M3 7 12 2l9 5v10l-9 5-9-5Z M3 7l9 5 9-5 M12 12v10 M7.5 4.5l9 5',
  home:'M3 3h7v7H3ZM14 3h7v7h-7ZM3 14h7v7H3ZM14 14h7v7h-7Z',
  reset:'M4 4v6h6 M4 10a8.5 8.5 0 1 1 1 7',arrow:'M4 12h16 M14 6l6 6-6 6',
  info:'M12 22a10 10 0 1 0-.001-20A10 10 0 1 0 12 22 M12 11v6 M12 7v.4',
  tick:'M4 12l5 5L20 6',more:'M9 5l7 7-7 7',down:'M5 9l7 7 7-7',
  warn:'M12 3 1.5 21h21Z M12 10v4 M12 17v.3',close:'M6 6l12 12M6 18 18 6',
  clock:'M12 22a10 10 0 1 0-.001-20A10 10 0 1 0 12 22 M12 6v6l4 2',
  layers:'M2 7l10-5 10 5-10 5ZM2 12l10 5 10-5 M2 17l10 5 10-5',
  lock:'M5 10h14v11H5Z M8 10V7a4 4 0 0 1 8 0v3 M12 14v3',
  building:'M2 21h20 M5 21V3h10v18 M15 9h5v12 M9 7h2m-2 4h2m-2 4h2',
  file:'M5 2h9l5 5v15H5Z M14 2v6h5 M9 12h6m-6 4h4',
  save:'M4 16v5h16v-5 M12 3v13 M7 11l5 5 5-5',sun:'M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5M17.5 17.5 19 19M5 19l1.5-1.5M17.5 6.5 19 5 M12 7a5 5 0 1 0 .001 10A5 5 0 0 0 12 7',
  book:'M3 4q5-1 9 2 4-3 9-2v15q-5-1-9 2-4-3-9-2ZM12 6v15',
  card:'M4 5h16v14H4Z M4 10h16M8 15h3',user:'M12 3a4 4 0 1 0 .001 8A4 4 0 0 0 12 3 M4 21a8 7 0 0 1 16 0',
  edit:'M4 16 17 3l4 4-13 13-5 1Z M14 6l4 4 M14 21h7',eye:'M2 12Q12-3 22 12 12 27 2 12 M12 9a3 3 0 1 0 .001 6A3 3 0 0 0 12 9',
  menu:'M3 6h18M3 12h18M3 18h18'
};
const icon = (name,size=18) => `<svg aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="${glyphs[name]}"/></svg>`;
const people = [
  ['林知远','销售','sales_1','blue'],['许嘉宁','技术售前','tech_1','teal'],['陈予安','财务','fin_1','violet'],
  ['方思辰','产品经理','pm_1','amber'],['姜若溪','知识管理员','curator_1','teal'],['周亦凡','其他租户','sales_2','gray']
];
const esc = s => String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const avatar = i => `<span class="avatar ${people[i][3]}">${people[i][0].slice(-2)}</span>`;
const mark = (s,c='blue') => `<span class="tag ${c}">${s}</span>`;
const square = (i,c='blue') => `<span class="square ${c}">${icon(i,21)}</span>`;
const btn = (act,text,cls='',ico='',off=false) => `<button type="button" class="btn ${cls}" data-act="${act}" ${off?'disabled':''}>${ico?icon(ico,16):''}${text}</button>`;
const tool = (act,label,ico) => `<button type="button" data-act="${act}" class="tool" title="${label}" aria-label="${label}">${icon(ico)}</button>`;
const go = (n,txt,cls='primary') => btn('go:'+n,txt+icon('arrow',16),cls);
const line = (a,b,cls='') => `<div class="pair ${cls}"><span>${a}</span><strong>${b}</strong></div>`;
const head = (title,right='') => `<div class="panel-head"><h2>${title}</h2>${right}</div>`;
const hint = (text,c='blue',ico='info') => `<div class="hint ${c}">${icon(ico,17)}<span>${text}</span></div>`;
const heading = (title,summary,act='') => `<div class="heading"><div><h1>${title}</h1><p>${summary}</p></div><div class="actions">${act}</div></div>`;
const stages = ['需求确认','方案选型','报价核算','审批会签','项目交付'];
const products = [
  ['门禁读头','READER',800],['控制器','CTRL',4600],['统一管理平台','PLATFORM',68000],['安装调试','INSTALL',24800]
];
const money = cents => (cents/100).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});
const yuan = cents => '¥ '+money(cents);
const initial = Number(document.body.dataset.start);
const id = n => 'D'+String(n).padStart(2,'0');
const route = () => /^#D(0[1-9]|1[0-5])$/.test(location.hash) ? Number(location.hash.slice(2)) : initial;
let page = route();
function fresh(n) {
  // Each entry is an independent fixture. Only an explicit scenario reset can prefill approvals.
  return {role:0,stage:2,sites:['80','80','80'],confirmed:true,rate:'8',version:1,
    sent:n===6||n===7, reviews:n===7?[true,true]:[false,false], rejected:'',actor:0,
    packed:false, revoked:false, checked:[],filter:'all',missing:false};
}
let state = fresh(page);
function requirementsOK() {
  return state.sites.every(v=>/^[1-9]\d{0,2}$/.test(v)) && state.sites.reduce((sum,v)=>sum+Number(v),0)===240;
}
function price(rate=state.rate,sites=state.sites) {
  // Integer cents, discount in basis points, tax rounded half-up per line.
  // Discount above 10% is an input validation error: no formal amounts or preview.
  const formatted = /^\d{1,2}(\.\d{1,2})?$/.test(rate);
  const bp = formatted ? Math.round(Number(rate)*100) : 0;
  const valid = formatted && bp <= 1000;
  const qty = [240,sites.reduce((n,v)=>n+Math.ceil(Number(v)/20),0),1,1];
  const rows = products.map(([name,sku,each],i)=>{
    const subtotal = each*100*qty[i];
    const net = Math.floor((subtotal*(10000-bp)+5000)/10000);
    const tax = Math.floor((net*13+50)/100);
    return {name,sku,each,qty:qty[i],net,tax,total:net+tax,subtotal};
  });
  const sum = key => rows.reduce((x,r)=>x+r[key],0);
  const total=sum('total'), remaining=36000000-total;
  const reason=!formatted?'请输入最多两位小数的折扣。':bp>1000?'折扣超过 10%，属于输入校验错误，禁止送审。':remaining<0?'超出预算 '+money(-remaining)+' 元，禁止送审。':'';
  return {rows,valid,net:sum('net'),tax:sum('tax'),base:sum('subtotal'),total,remaining,reason,dual:bp>500};
}
const ready = () => requirementsOK() && state.confirmed;
const approved = () => ready() && state.sent && !state.rejected && state.reviews[0] && (!price().dual || state.reviews[1]);
const statusText = () => !ready()?'待确认需求':state.rejected?'已驳回':state.packed?'已生成样例':approved()?'待申请交付':state.sent?'审批中':'报价草稿';
const project = () => `ACME　/　三园区门禁项目　<span class="mono">OP-001</span>`;

const navIcons=['','role','bag','note','ticket','branch','task','box','home','chat','branch','note','layers','calc','book','chart'];
const navLabels=['','角色与权限','我的商机','需求记录','报价单','版本比较','审批待办','交付中心','工作台','智能工作台','多 Agent 协作','需求分析','方案生成','报价试算','知识库','运行与评测'];
const sideNames=['','权限说明','商机助手','需求助手','报价助手','差异说明','审批依据','交付核对','工作指南','会话记录','协作助手','提取依据','方案助手','报价助手','知识助手','评测助手'];
const plane = size => `<svg width="${size}" height="${size}" viewBox="0 0 36 36" aria-hidden="true"><path fill="currentColor" d="M2 17 33 2 18 34l-3-12 13-15L12 20Z"/></svg>`;
const compact = matchMedia('(max-width:1240px)');
let panelOpen = !compact.matches, sideTab='chat';
compact.addEventListener('change',()=>{panelOpen=!compact.matches;toggleAside(panelOpen);});
function toggleAside(on) {
  panelOpen=on;
  $('#app').classList.toggle('panel-open',on);
  $('#assistantSwitch')?.setAttribute('aria-expanded',String(on));
}
function rail(who) {
  const nav = (n,label=navLabels[n]) => `<a href="#${id(n)}" data-act="go:${n}" ${n===page?'aria-current="page"':''}>${icon(navIcons[n],19)}<span>${label}</span>${n===6 && state.sent&&!state.rejected&&!approved()?'<b>'+state.reviews.slice(0,price().dual?2:1).filter(v=>!v).length+'</b>':''}</a>`;
  return `<button class="scrim" type="button" data-act="menu" aria-label="关闭目录"></button><aside id="rail">
  <div class="brand">${plane(34)}商机智航</div>
  <button type="button" class="searchbox" data-act="search">${icon('search',17)}搜索<kbd>Ctrl K</kbd></button>
  <nav aria-label="场景导航">${[8,2,4,6,7].map(n=>nav(n)).join('')}<hr>
    <button type="button" data-act="catalog">${icon('box',19)}产品目录</button>${nav(14)}
    <hr>${[9,10,11,12,13,15].map(n=>nav(n)).join('')}
    <hr>${[3,5,1].map(n=>nav(n)).join('')}
  </nav>
  <div class="rail-tail">${who===0?'<img src="assets/lin.svg" width="35" height="35" alt="">':avatar(who)}
    <div>${people[who][0]}<small>${who===0?'销售部':people[who][1]}</small></div>
    ${tool('settings','演练设置','gear')}
  </div></aside>`;
}
function render() {
  const who = page===6 && state.sent ? state.actor+1 : page===1 ? state.role : page===14 ? (window.opsContext().reviewer?4:3) : page===12 ? 1 : 0;
  const business=[2,3,4,5,6,7,11,12,13].includes(page);
  const crumb=business?`<button data-act="go:2">我的商机</button><span>/</span><button data-act="go:2">三园区门禁项目</button><span>/</span>`:'<span>商机智航</span><span>/</span>';
  document.title=names[page]+' · 商机智航设计预览';
  $('#app').dataset.view=id(page);
  $('#app').innerHTML=rail(who)+`<div class="desk"><header>
    <div class="crumb">${tool('menu','目录','menu')}${crumb}<b>${page===2?names[page]:navLabels[page]}</b></div>
    <div class="controls">${btn('about',id(page)+' · 模拟演练','ghost','layers')}${tool('reset','重置当前演练','reset')}${tool('theme','切换明暗主题','sun')}<i></i>
    <button type="button" id="assistantSwitch" data-act="aside" aria-controls="assistantPane" aria-expanded="${panelOpen}">${icon('sidebar',20)}${sideNames[page]}</button></div>
  </header><div class="workspace"><main>${scenes[page]()}</main>
  <button data-act="hideAside" class="assistant-shade" aria-label="收起侧栏"></button>
  <aside id="assistantPane" aria-label="${sideNames[page]}">${assistantPanel()}</aside></div></div>`;
  const selected=$('nav [aria-current]');
  if(selected)selected.scrollIntoView({block:'nearest'});
  toggleAside(panelOpen);
  afterRender();
}
