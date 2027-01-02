'use strict';
const $=s=>document.querySelector(s);
const names=['','角色与权限','我的商机','需求确认','方案报价','版本比较','审批中心','交付中心','销售工作台','智能工作台','协作回放','需求分析','部署方案','折扣试算','企业知识库','运行与评测','商机列表','新建商机','客户历史','商机详情','资料检索','变更影响预览','协作记录','受派待办','交付文件','错误与恢复','项目进度'];
const icons=['','shield-check','briefcase-business','clipboard-list','file-text','git-compare-arrows','clipboard-check','package-check','layout-dashboard','sparkles','workflow','scan-text','boxes','calculator','book-open','chart-no-axes-combined','folders','plus','history','briefcase-business','file-search','git-branch','history','list-checks','file-check-2','circle-alert','route'];
const roles={sales_1:'销售负责人',tech_1:'技术审核',fin_1:'财务审核',pm_1:'产品经理',curator_1:'知识管理员',sales_2:'异租户销售'};
const limits=['本人商机、报价与交付','受派任务的配置与证据','受派任务的金额与预算','提出知识变更','独立审核与发布','仅本租户的本人商机'];
const nav=[['项目协作',[26,23]],['销售空间',[8,16,3,12,4,6,7]],['智能协作',[9,10,20,14,15]],['系统',[1]]];
const req='三个园区共装 240 个读头，各园区 80 个，预算 36 万元含税。全新部署，需要统一平台和安装服务，申请打九二折。';
const sku=['READER','CTRL','PLATFORM','INSTALL'],goods=['门禁读头','控制器','统一管理平台','安装调试'],units=['个','台','套','项'];
const src=['reader','board','platform','kit'];
let state={id:'OP-001',record:null,planned:true,quote:true,platform:true,install:true,budget:36000000n,role:'sales_1',sites:['80','80','80'],confirmed:true,checked:[true,true,true,true],message:req,
 rev:1,round:0,status:'草稿',disc:8,trial:'10',yes:[],reason:'',reject:'',history:[],stale:false,revoked:false,matched:false};
let s=state;
const ledgers=new Map([[s.id,s]]);
const params=new URLSearchParams(location.search);
const id=n=>'D'+String(n).padStart(2,'0');
const scene=params.get('scene')||document.documentElement.dataset.scene||'D04';
let mapExpanded=false;
let page=+(location.hash.slice(2)||scene.slice(1)),menu=false,collapsed=false;
const scenario={
 ...(typeof opScenarios==='function'?opScenarios():{}),
 acctError:()=>17, acctEmpty:()=>16, acctDraft:()=>19, acctMismatch:()=>19,
 D26(){scenario.partial();return 26},
 trackTech(){scenario.D06();return 26},trackFin(){scenario.partial();s.role='fin_1';return 26},
 trackRejected(){scenario.rejected();return 26},trackDelivered(){scenario.D24();return 26},
 D23(){scenario.D06();return 23},D24(){scenario.D07();s.status='已交付';return 24},
 finList(){scenario.finance();return 23},deniedFile(){scenario.revoked();return 24},
 conflict:()=>25,pastDue(){scenario.expired();return 25},
 noReviewer(){s.guard='reviewer';return 4},oldPrice(){s.guard='price';return 4},
 blockedBudget(){s.disc=5;return 4},
 partial(){scenario.pending();s.yes=['tech_1'];return 6},
 generationFailed(){scenario.D07();s.retry='failed';return 7},
 uncertain(){scenario.D07();s.retry='unknown';return 7},
 completed(){scenario.D24();return 7},
 reviewHistory(){scenario.D06();s.yes=['tech_1'];return 23},
 duplicateDecision(){scenario.reviewHistory();s.duplicate=true;return 23},
 rejectForm(){return scenario.finance()},reviseForm:()=>13,quotePreview:()=>4,
 submitForm:()=>4,acceptForm(){return scenario.D06()},deliveryForm(){return scenario.D07()},
 quoteFile(){return scenario.D24()},proposalFile(){return scenario.D24()},
 citationFile(){return scenario.D24()},manifestFile(){return scenario.D24()},
 originalEvidence:()=>12, matched(){s.matched=true;return 9},
 clarification(){scenario.missing();return 11},

 missing(){s.message=req.replace('各园区 80 个，','');s.sites=['','',''];unconfirm();return 3},
 invalid(){s.trial='11';return 13},budget(){s.trial='5';return 13},
 pending(){s.round=1;s.status='待审批';return 6},
 rejected(){scenario.pending();s.status='已驳回';s.reject='需调整折扣';s.rejectedBy='fin_1';s.yes=['tech_1'];return 6},
 expired(){scenario.pending();s.status='已过期';return 7},
 revoked(){scenario.D07();s.status='已交付';s.revoked=true;return 7},
 evidence(){s.stale=true;unconfirm();s.confirmed=true;return 12},
 other(){s.role='sales_2';return 2},
 finance(){scenario.pending();s.role='fin_1';return 6},
 D05(){s.history=[{disc:8,rev:1}];s.rev=2;s.disc=10;s.reason='根据客户反馈调整折扣';return 5},
 D06(){scenario.pending();s.role='tech_1';return 6},
 D07(){scenario.pending();s.status='已批准';s.yes=['tech_1','fin_1'];return 7},
 D14(){s.role='pm_1';return 14}
};
if(Object.hasOwn(scenario,scene)){const target=scenario[scene]();if(!location.hash)page=target}
else if(!names[page]||id(page)!==scene&&!location.hash)window.sceneError='未知场景';
function unconfirm(){s.confirmed=false;s.checked=[false,false,false,false]}
const esc=t=>String(t).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const ico=(name)=>`<svg class="icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${glyphs[name]||glyphs.info}</svg>`;
const btn=(label,action,icon='',cls='',disabled=false)=>`<button type="button" data-act="${action}" class="btn ${cls}" ${disabled?'disabled':''}>${icon?ico(icon):''}${label}</button>`;
const tool=(label,act,icon)=>`<button type="button" aria-label="${label}" title="${label}" data-act="${act}" class="tool">${ico(icon)}</button>`;
const badge=(label,type='')=>`<span class="badge ${type}">${label}</span>`;
const panel=(title,body,tools='')=>`<section class="panel"><header class="between"><h2>${title}</h2>${tools}</header>${body}</section>`;
const split=(left,right)=>`<div class="split"><div class="stack">${left}</div><div class="stack">${right}</div></div>`;
const pad=t=>`<div class="pad stack">${t}</div>`;
const line=(a,b)=>`<div class="between pair"><span class="muted">${a}</span><span>${b}</span></div>`;
const note=(t,type='')=>`<div class="note ${type}">${ico(type==='good'?'circle-check':type?'triangle-alert':'info')}<span>${t}</span></div>`;
function money(x){
 const cents=BigInt(x),abs=cents<0n?-cents:cents;
 return (cents<0n?'−':'')+(abs/100n).toLocaleString('en-US')+'.'+String(abs%100n).padStart(2,'0')
}
const yen=x=>'¥'+money(x);
const sales=()=>s.role==='sales_1',reviewer=()=>['tech_1','fin_1'].includes(s.role),ready=(d=s)=>d.confirmed&&d.planned&&parts(d).every(i=>d.checked[i])&&!d.stale;
const editable=()=>s.status==='草稿'&&!s.history.length&&(!s.record||!s.quote);
const allowed=n=>n===1||n===26||(sales()&&![14,21,23].includes(n))||(reviewer()&&[6,23].includes(n))||(s.role==='sales_2'&&[2,16].includes(n))||(['pm_1','curator_1'].includes(s.role)&&[14,21].includes(n));
const home=()=>sales()?s.record?nextPage():4:reviewer()?assigned()?6:23:s.role==='sales_2'?2:14;
const roleIds=(d=s)=>d.disc>5?['tech_1','fin_1']:['tech_1'];
const assigned=(d=s)=>reviewer()&&d.round>0&&roleIds(d).includes(s.role);
const titleOf=d=>d.record?.title||'三园区门禁项目';
const parts=(d=s)=>[0,1,...(d.platform?[2]:[]),...(d.install?[3]:[])];
const qtyFor=d=>[d.sites.reduce((a,n)=>a+Number(n),0),d.sites.reduce((a,n)=>a+Math.ceil(+n/20),0),1,1];
const siteName=i=>'园区 '+(i<26?String.fromCharCode(65+i):String.fromCharCode(64+Math.floor(i/26))+String.fromCharCode(65+i%26));
function nextPage(d=s){
 if(!d.confirmed||!d.planned)return d.record?19:3;
 if(!ready(d)||!d.quote)return 12;
 if(d.status==='草稿')return 4;
 if(['已过期','已驳回'].includes(d.status))return 13;
 return d.status==='待审批'?6:d.status==='已交付'&&!d.revoked?24:7
}
function selectDeal(key){
 const target=ledgers.get(key);
 if(!target||!sales()&&!assigned(target))return false;
 target.role=s.role;
 s=state=target;
 return true
}
function activateDeal(r){
 if(!sales())return;
 if(!r)return selectDeal('OP-001');
 if(ledgers.has(r.id))return selectDeal(r.id);
 const deal={id:r.id,record:r,role:s.role,sites:[],confirmed:false,planned:false,quote:false,checked:[],stale:false,
  message:r.raw_request,matched:false,budget:0n,platform:false,install:false,rev:1,round:0,status:'草稿',disc:0,trial:'10',
  yes:[],reason:'',reject:'',history:[],revoked:false};
 ledgers.set(r.id,deal);
 selectDeal(r.id);
 syncDeal(r)
}
function invalidateDeal(){
 if(!sales()||!s.record||s.quote)return;
 unconfirm();s.planned=false;s.stale=false
}
function syncDeal(r){
 if(!sales()||s.record!==r||s.quote)return;
 if(s.confirmed&&s.reqRev===r.rev&&r.confirmed)return;
 invalidateDeal();
 const f=r.fields;
 const [whole,frac='']=(f.budget_incl_tax||r.budget_incl_tax).split('.');
 s.budget=BigInt(whole)*100n+BigInt(frac.padEnd(2,'0'));
 if(!r.confirmed)return;
 Object.assign(s,{confirmed:true,reqRev:r.rev,sites:f.site_readers.split(/[,，]/).map(n=>String(Number(n.trim()))),
  platform:f.needs_platform==='true',install:f.needs_install==='true',disc:Number(f.discount_requested),trial:Number(f.discount_requested)===10?'8':'10'})
}
function calc(d=s.disc,deal=s){
 if(!/^\d{1,2}(?:\.\d{1,4})?$/.test(String(d))||+d>10||!ready(deal)||!deal.quote)return null;
 const qty=qtyFor(deal),factor=1000000n-BigInt(Math.round(Number(d)*10000));
 // A permitted 100-park order can exceed Number precision before division.
 const rows=parts(deal).map(i=>{
  const price=[800,4600,68000,24800][i]*100,sub=price*qty[i];
  const net=Number((BigInt(sub)*factor+500000n)/1000000n),tax=Math.floor((net*13+50)/100);
  return {i,qty:qty[i],price,sub,net,tax,gross:net+tax}
 });
 const sum=k=>rows.reduce((a,r)=>a+r[k],0);
 return {rows,sub:sum('sub'),net:sum('net'),tax:sum('tax'),gross:sum('gross'),budget:deal.budget,room:deal.budget-BigInt(sum('gross'))}
}
const product=i=>`<div class="product"><img src="../03-system/assets/${src[i]}.svg" alt=""><div>${goods[i]}<small>${sku[i]}</small></div></div>`;
const table=(heads,rows,cl='')=>`<div class="scroll"><table class="${cl}"><thead><tr>${heads.map(h=>`<th scope="col">${h}</th>`).join('')}</tr></thead><tbody>${rows.map(row=>`<tr>${row.map((t,j)=>`<td data-field="${esc(heads[j])}">${t}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
const pilot=(pose='')=>`<img alt="" class="pilot" src="../${pose?'04-poses/'+pose:'02-ip/pilot'}.png">`;
const brand=`<svg viewBox="0 0 36 36" class="brandmark" aria-hidden="true"><path fill="var(--sky)" d="M1 16 35 2 14 21Z"/><path fill="var(--wing)" d="M14 21 35 2 24 34Z"/><path fill="var(--ice)" d="M14 21 14 31 19 26Z"/></svg>`;
function sidebar(){
 return `<aside class="${menu?'open':''}"><div class="brand">${brand}<strong>商机智航</strong></div><nav>${nav.map(([label,ns])=>{
 const a=ns.filter(n=>allowed(n)||sales()&&n===14);return a.length?`<p>${reviewer()&&label==='销售空间'?'审核工作区':label}</p>${a.map(n=>`<button type="button" title="${names[n]}" class="nav" ${n===({2:16,5:4,13:4,11:9,17:16,18:16,19:16,21:14,22:10,24:7}[page]||page)?'aria-current="page"':''} aria-label="${names[n]}" data-act="go${n}">${ico(icons[n])}<span>${names[n]}</span></button>`).join('')}`:''}).join('')}</nav>
 <button type="button" class="identity" data-act="roles" title="切换演示身份"><span class="avatar">${roles[s.role][0]}</span><span>${roles[s.role]}<small>${s.role}</small></span>${ico('chevrons-up-down')}</button></aside>`;
}
const info=()=>sales()&&[2,3,4,5,6,7,8,11,12,13,16,17,18,19,24].includes(page);
function steps(){
 const list=[2,s.record?19:3,12,4,6,7],current=!s.confirmed?1:!ready()||!s.quote?2:s.status==='草稿'||['已驳回','已过期'].includes(s.status)?3:s.status==='待审批'?4:5;
 return `<div class="steps">${list.map((n,i)=>`<button type="button" data-act="go${n}" ${n===page?'aria-current="step"':''} class="${i<current||s.status==='已交付'?'done':''} ${n===page?'chosen':''}"><b>${i<current||s.status==='已交付'?ico('check'):i+1}</b>${['商机建档','需求确认','部署方案','方案报价','人工审批','交付归档'][i]}</button>`).join('<i></i>')}</div>`;
}
function draw(){
 if(!allowed(page)||!names[page])page=home();
 if(sales()&&s.record&&page===3)page=19;
 if(page===26)prepareProgress();
 const p=content(),project=info()&&![2,8,16,17,18,19,24].includes(page);
 document.title=names[page]+' | 商机智航';
 $('#app').className=((collapsed||page===26&&!mapExpanded&&innerWidth<=1190)?'compact ':'')+(page===26?'tracking':'');
 $('#app').innerHTML=sidebar()+(menu?'<button type="button" class="veil" aria-label="收起菜单" data-act="menu"></button>':'')+`<main>
 <div class="bar"><div class="row">${tool('切换导航','menu','panel-left')}<span class="crumb">${info()?'销售空间':page===1?'系统':page===26?'项目协作':'工作空间'}</span>${ico('chevron-right')}<strong>${names[page]}</strong></div>
 <div class="row"><button type="button" class="search" aria-label="搜索页面" data-act="search">${ico('search')}<span>搜索页面</span><kbd>Ctrl K</kbd></button><span class="demo">离线演示</span>${tool('重置演示','reset','rotate-ccw')}${tool('操作指南','help','circle-help')}</div></div>
 <div class="wrap"><div class="between heading"><div><div class="row"><h1 tabindex="-1">${project&&[3,4,12].includes(page)?esc(titleOf(s)):names[page]}</h1>${project?badge(ready()&&s.quote?`V${s.rev} ${s.status}`:s.confirmed?s.planned?'待核验':'需求已确认':'待补充',s.status==='已批准'?'good':['已过期','已驳回'].includes(s.status)?'bad':''):''}</div>
 <p class="subtitle">${project?`${ico('building-2')} ACME <em></em> ${s.id} <em></em> ${p.sub||'负责人 sales_1'}`:p.sub||roles[s.role]}</p></div><div class="row">${p.tools||''}</div></div>
 ${[2,3,4,5,12,13,6,7,19,24].includes(page)&&sales()?steps():''}${p.body}
 </div></main>`;
 if(page===3)feedback();
 if(page===26)mountProgress();
 if(innerWidth<900&&$('.steps .chosen')){const steps=$('.steps');steps.scrollLeft=$('.steps .chosen').offsetLeft-steps.clientWidth/2}
 window.sceneReady=true;
}
let timer;
function toast(t){clearTimeout(timer);$('#toast').textContent=t;timer=setTimeout(()=>$('#toast').textContent='',3200)}
function go(n){
 if(!allowed(n))return roleDialog();
 if(sales()&&n===3&&s.record)n=19;
 menu=false;stopMatch();page=n;
 if(location.hash!=='#'+id(n))history.pushState({},'','#'+id(n));
 draw();$('.wrap').classList.add('changed');window.scrollTo(0,0);$('h1').focus({preventScroll:true})
}
window.addEventListener('popstate',()=>{closeModal();page=Number(location.hash.slice(2))||home();draw()});




