// Isolated local projects. An exercise owns its own store and never writes the main session.
const startD04=find('workspace').innerHTML, originalHeader=find('top').innerHTML
const sceneTable=new Map(catalog.map(s=>[s.id,s]))
const all=(s,root=document)=>Array.from(root.querySelectorAll(s))
const esc=s=>String(s??'').replace(/[&<>"']/g,k=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[k]))
const statusName={new:'待确认',confirmed:'已确认',draft:'草稿',review:'审批中',approved:'已批准',rejected:'已驳回',expired:'已过期',revoked:'已撤销',delivered:'已交付',superseded:'已替代'}
const makeProject=(data={})=>({title:'三园区门禁项目',customer:'ACME',request:original,budget:360000,code:'OP-001',sites:[80,80,80],discount:8,v:1,round:0,status:'draft',release:'K1',digest:'421cf87c…',decisions:{},versions:[],kb:{release:'K1',stage:'draft'},...data})
const fresh=()=>({projects:[makeProject()],selected:0,key:'D08',who:'S',back:[]})
const cacheKey='op-pilot/atlas/proto-v1'
function syncKb(){for(const d of work.projects)d.kb=work.projects[0].kb}
let work=fresh(),storeMain=work,lab=null,compact=false,noticeTimer
try{const saved=JSON.parse(sessionStorage.getItem(cacheKey));if(saved?.projects?.length&&sceneTable.has(saved.key))storeMain=work=saved}catch{}
syncKb()
function save(){
 if(lab)return
 try{sessionStorage.setItem(cacheKey,JSON.stringify(storeMain))}catch{}
}
function db(){return work.projects[work.selected]}
function create(data){
 let code='OP-'+String(work.projects.length+1).padStart(3,'0')
 work.projects.push(makeProject({...data,kb:db().kb,release:db().kb.release,status:'new',code}))
 work.selected=work.projects.length-1;work.back=[];save();return db()
}
function select(code){
 const n=work.projects.findIndex(d=>d.code===code)
 if(n<0)return false
 if(n!==work.selected){work.selected=n;work.back=[]}
 save();return true
}
function msg(t){
 const el=find('tip');el.textContent=t;el.classList.add('show');clearTimeout(noticeTimer)
 noticeTimer=setTimeout(()=>el.classList.remove('show'),3200)
}
function calc(discount=db().discount,project=db()){
 const rate=Math.round(Number(discount)*100)
 if(!Number.isFinite(rate)||rate<0||rate>1000)throw Error('折扣越界')
 const qty=[project.sites.reduce((s,n)=>s+Number(n),0),project.sites.reduce((s,n)=>s+Math.ceil(n/20),0),1,1]
 let n=0,t=0
 const lines=qty.map((units,i)=>{
  const price=Number(pr.items[i].unit_price_excl_tax)
  const cents=BigInt(Math.round(price*100))*BigInt(units)
  const net=Number((cents*BigInt(10000-rate)+5000n)/10000n)
  const tax=Number((BigInt(net)*13n+50n)/100n)
  n+=net;t+=tax
  return {qty:units,price,net:net/100,tax:tax/100,total:(net+tax)/100}
 })
 return {qty,lines,net:n/100,tax:t/100,total:(n+t)/100}
}
const needsFinance=()=>Number(db().discount)>5
const required=()=>needsFinance()?['T','F']:['T']
const pendingRole=()=>required().find(k=>!db().decisions[k])
const activeTask=k=>db().status==='review'&&required().includes(k)&&!db().decisions[k]
const inbox=k=>activeTask(k)?(k==='F'?'finList':'D23'):'zero'
function targetDelivery(){
 const d=db(),dl=d.delivery?.v===d.v?d.delivery:null
 return dl?.blocked||(['creating','generationFailed','uncertain'].includes(dl?.stage)?dl.stage:null)||({delivered:'completed',approved:'D07',review:'waiting',rejected:'rejectDelivery',expired:'expired',revoked:'revoked',superseded:'obsolete'})[d.status]||quoteEntry()
}
const quoteEntry=()=>db().status==='new'?'D03':db().status==='confirmed'?'D12':'D04'
const progress=()=>({new:'D03',confirmed:'D12',draft:'D04',delivered:'trackDelivered',rejected:'trackRejected',expired:'expired',revoked:'withdrawn',review:Object.keys(db().decisions).length?'D26':'pending',approved:'D26'})[db().status]||'D04'
function seed(k){
 if(!sceneTable.has(k))return
 save();lab=k;work=fresh()
 const s=sceneTable.get(k),d=db()
 work.key=k;work.who=s.user
 if(['D03','D09','D11','D17','D19'].includes(s.page))d.status='new'
 if(s.page==='D12')d.status='confirmed'
 if(k==='blockedBudget')d.discount=5
 if(k==='budget')d.testRate=5
 if(k==='invalid'||k==='quoteRange'||k==='reviseRange')d.testRate=11
 if(['D05','conflict'].includes(k)){d.versions.push({v:1,discount:8,status:'superseded',total:353464});d.v=2;d.discount=10;d.change='调整优惠至 10%'}
 if(['D06','D23','D26'].includes(s.page)||k==='repeated'){d.status='review';d.round=1}
 if(['partial','D26','duplicateDecision','reviewHistory','rejected','trackRejected','rejectDelivery'].includes(k))d.decisions.T='yes'
 if(['rejected','trackRejected','closed','rejectDelivery'].includes(k)){d.decisions.F='no';d.reason='需调整折扣';d.status='rejected'}
 if(['zero','self','superseded'].includes(k))d.status='draft'
 if(['pastDue','roundExpired'].includes(k))d.status='expired'
 if(k==='withdrawn')d.status='revoked'
 if(['locked','trackDelivered'].includes(k)){d.status='delivered';d.decisions={T:'yes',F:'yes'};d.round=1}
 if(k==='unknown'){d.release='K2';d.kb.release='K2'}
 if(k==='unconfirmed')d.status='new'
 if(['07','24'].includes(s.page.slice(1)))window.liveDelivery?.seed(k)
 if(['14','21','15','10','22'].includes(s.page.slice(1)))window.liveKnowledge?.seed(k)
 if(['03','11','09','16','17','18','19'].includes(s.page.slice(1)))window.liveIntake?.seed(k)
 paintScene()
}
function leaveLab(){lab=null;work=storeMain;paintScene()}
function go(k,who,record=true){
 if(!sceneTable.has(k))return msg('请从流程导航选择可用操作')
 const d=db()
 if(k==='D07'){if(['new','confirmed','draft'].includes(d.status)&&!d.delivery?.blocked){popup('交付尚未开放',note('需要先完成审批','核对报价并提交审批。全部所需岗位同意后，由销售单独申请。'),'返回当前步骤',()=>go(quoteEntry()));return}k=targetDelivery()}
 if(k==='D24'&&(d.status!=='delivered'||d.delivery?.blocked))k=targetDelivery()
 if(k==='D04')k=quoteEntry()
 if(k==='D12'&&d.status==='new')k='unconfirmed'
 if(k==='D12'&&d.status==='confirmed'&&d.kb.release==='K2'&&!d.platformConfirmed)k='unknown'
 if(k==='D26')k=progress()
 
 if(k==='reviseForm'&&d.status==='delivered')k='locked'
 if(['D23','finList'].includes(k))k=inbox(k==='D23'?'T':'F')
 if(['D06','finance'].includes(k)&&!activeTask(k==='finance'?'F':'T'))k='zero'
 const nextRole=who||(['reviewHistory','zero','acceptForm','rejectForm','reasonRequired'].includes(k)&&['T','F'].includes(role)?role:sceneTable.get(k).user)
 if(record&&work.key!==k){work.back.push([work.key,work.who]);if(work.back.length>45)work.back.shift()}
 if(work.once&&(work.once.project!==d.code||work.once.v!==d.v||work.once.who!==nextRole||!['D04','submitForm','D06','finance','D07','deliveryForm','D24'].includes(k)))delete work.once
 work.key=k;work.who=nextRole;save();paintScene()
}
function replaceText(root,map){
 const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT)
 const keys=Object.keys(map).sort((a,b)=>b.length-a.length)
 if(!keys.length)return
 const pattern=new RegExp(keys.map(k=>k.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')).join('|'),'g')
 while(walker.nextNode()){
  const n=walker.currentNode
  if(n.parentElement.closest('svg,textarea,input,script,style'))continue
  n.data=n.data.replace(pattern,m=>map[m])
 }
}
const intakePages=['16','17','18','19','09','11','03'],knowledgePages=['14','21','10','22','15']
function subFlow(){
 if(intakePages.includes(pn))return window.liveIntake
 if(knowledgePages.includes(pn))return window.liveKnowledge
 if(['07','24'].includes(pn))return window.liveDelivery
}
function paintScene(){
 find('picker').close();find('tip').classList.remove('show')
 all('body>.scrim').forEach(e=>e.remove())
 r=sceneTable.get(work.key);id=r.id;pn=r.page.slice(1);role=work.who;icn=0
 document.title='商机智航 · '+r.title+' · 交互原型'
 find('top').innerHTML=originalHeader
 shell()
 if(D('D04'))find('workspace').innerHTML=startD04
 else if(['08','01','16','17','18','19','02'].includes(pn))sales()
 else if(knowledgePages.includes(pn))knowledge()
 else if(['07','24'].includes(pn))delivery()
 else if(['03','09','11','12','20'].includes(pn))requirements()
 else if(['04','05','13'].includes(pn))pricing()
 else if(pn==='25')recovery()
 else review()
 const d=db()
 for(const el of all('#workspace,body>.scrim'))replaceText(el,{'OP-001':d.code,'三园区门禁项目':d.title,'ACME':d.customer,'报价 V1':'报价 V'+d.v})
 if(subFlow())subFlow().paint()
 else paintBusiness()
 renderTools()
 bindControls()
 window.scrollTo(0,0)
 save()
}
window.live={get db(){return db()},go,msg,save,esc,create,select,projects:()=>work.projects,calc,money,open:(...args)=>popup(...args)}

