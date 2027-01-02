'use strict';
// W01–W07. Each registration owns its requirement and downstream deal.
const accounts = (() => {
 const blank = () => ({account_id:'',title:'',budget_incl_tax:'',currency:'CNY',raw_request:'',message_id:''});
 const sample = () => ({account_id:'ACME',title:'三园区门禁新装项目',budget_incl_tax:'360000.00',currency:'CNY',raw_request:req,message_id:''});
 const baseFields = reg => ({site_readers:'',readers_total:'',budget_incl_tax:reg.budget_incl_tax,currency:'CNY',needs_platform:'',needs_install:'',discount_requested:'',reference:''});
 const exampleFields = {site_readers:'80, 80, 80',readers_total:'240',needs_platform:'true',needs_install:'true',discount_requested:'8'};
 const labels = {site_readers:'各园区读头数量',readers_total:'读头总数',budget_incl_tax:'含税预算（元）',currency:'币种',needs_platform:'统一管理平台',needs_install:'安装调试',discount_requested:'申请优惠（%）'};
 const amount = /^(0|[1-9]\d{0,15})(\.\d{1,2})?$/;
 const cash = value => {
  const [whole,frac='']=value.split('.');
  return '¥'+BigInt(whole).toLocaleString('en-US')+'.'+frac.padEnd(2,'0')
 };
 const items=[];
 let form=blank(),errors={},selected,query='',filter='',offset=0;
 const orig=()=>({id:'OP-001',title:'三园区门禁项目',account_id:'ACME',budget_incl_tax:'360000.00',message_id:'m-001',created:'2026-12-31 16:40',rev:1,confirmed:ledgers.get('OP-001')?.confirmed});
 const moneyError='请输入非负金额，最多两位小数。';
 function registrationErrors(f){
  const e={};
  if(f.account_id!=='ACME')e.account_id='本演示仅可关联客户 ACME。';
  if(!f.title||f.title.length>200||/[\x00-\x1f]/.test(f.title))e.title='请输入 1 至 200 字商机标题。';
  if(!amount.test(f.budget_incl_tax))e.budget_incl_tax=moneyError;
  if(f.currency!=='CNY')e.currency='请选择人民币。';
  if(f.raw_request.length>4000||f.raw_request.includes('\0'))e.raw_request='请填写不超过 4,000 字的原话。';
  if(f.message_id){
   if(!f.raw_request)e.message_id='填写编号前请先录入客户原话。';
   else if(!/^[A-Za-z0-9_.:-]{1,128}$/.test(f.message_id))e.message_id='请输入字母、数字、下划线、点、冒号或短横线。';
   else if([orig(),...items].some(r=>r.message_id===f.message_id))e.message_id='该编号不可用。请更换编号或留空自动生成。'
  }
  return e
 }
 function create(f,seed=false){
  const serial=items.length+2;
  let mid=f.message_id;
  if(f.raw_request&&!mid){
   let i=serial;
   do {mid='m-demo-'+i++} while(items.some(r=>r.message_id===mid))
  }
  selected={...f,id:'OP-'+String(serial).padStart(3,'0'),message_id:mid,created:seed?'2026-12-31 16:40':new Date().toISOString().slice(0,16).replace('T',' '),
   rev:0,confirmed:false,fields:baseFields(f),errors:{},missing:[]};
  items.unshift(selected);
  if(!seed)activateDeal(selected)
 }
 const clean = obj => Object.fromEntries(Object.entries(obj).map(([k,v])=>[k,v.trim()]));
 function validate(f){
  const e={},values=f.site_readers.split(/[,，]/).map(n=>n.trim());
  if(f.site_readers&&(values.length>100||values.some(n=>!/^\d+$/.test(n)||+n<1||+n>1000000)))e.site_readers='每个园区填写 1 至 1,000,000 的整数，最多 100 个园区。';
  if(f.readers_total&&(!/^\d+$/.test(f.readers_total)||+f.readers_total<1||+f.readers_total>100000000))e.readers_total='总数须为 1 至 100,000,000 的整数。';
  if(f.site_readers&&f.readers_total&&!e.site_readers&&!e.readers_total){
   const sum=values.reduce((a,v)=>a+Number(v),0);
   if(+f.readers_total!==sum)e.site_readers='各园区合计 '+sum+' 个，与读头总数不一致。'
  }
  if(f.budget_incl_tax&&!amount.test(f.budget_incl_tax))e.budget_incl_tax=moneyError;
  if(f.discount_requested&&(!/^(?:0|[1-9]\d?)(?:\.\d{1,4})?$/.test(f.discount_requested)||+f.discount_requested>10))e.discount_requested='请输入 0 至 10，最多四位小数。';
  return e
 }
 function save(r,confirm){
  const fields=clean(r.fields);
  r.errors=validate(fields);
  if(Object.keys(r.errors).length)return;
  r.fields=fields;
  r.missing=Object.keys(labels).filter(k=>k!=='readers_total'&&!fields[k]);
  const confirmed=confirm&&!r.missing.length;
  const snapshot=JSON.stringify({fields,confirmed});
  if(!confirm||r.saved!==snapshot)r.rev++;
  r.saved=snapshot;r.confirmed=confirmed;r.edited=false;
 }
 function seed(){
  create({...sample(),message_id:'m-ui-001'},true);
  if(scene==='acctError'){
   form={...sample(),budget_incl_tax:'360000.123',message_id:'m-001'};
   errors=registrationErrors(form)
  }
  if(scene==='acctEmpty')query=filter='OTHER';
  if(scene==='acctDraft'||scene==='acctMismatch'){
   Object.assign(selected.fields,exampleFields,{site_readers:''});
   save(selected,true);
   if(scene==='acctMismatch'){
    selected.fields.site_readers='80, 80, 79';
    selected.errors=validate(selected.fields)
   }
  }
 }
 const back=()=>btn('返回列表','go16','undo-2');
 const newButton=()=>action('新建商机','go17','plus');
 const historyButton=()=>btn('客户历史','acc-history','history');
 const grid=fields=>'<div class="acc-grid">'+fields+'</div>';
 function field(k,label,options={}){
  const source=page===17?form:selected.fields;
  const err=(page===17?errors:selected.errors)[k];
  const value=source[k],name='acc-'+k,required=page===17&&!['message_id','raw_request'].includes(k);
  const attrs=`id="${name}" name="${name}" autocomplete="off" ${page===19&&s.quote?'disabled':''} ${required?'required':''} ${err?'aria-invalid="true"':''} ${err||options.hint?'aria-describedby="'+name+'-hint"':''}`;
  const input=options.choices?`<select ${attrs}>${Object.entries(options.choices).map(([v,t])=>`<option value="${v}" ${value===v?'selected':''}>${t}</option>`).join('')}</select>`:
   k==='raw_request'?`<textarea ${attrs} rows="4" maxlength="4000" placeholder="仅录入合成样例">${esc(value)}</textarea>`:
   `<input type="text" ${attrs} value="${esc(value)}" placeholder="${options.placeholder||''}" ${options.max?'maxlength="'+options.max+'"':''} ${options.mode?'inputmode="'+options.mode+'"':''}>`;
  return `<div><label for="${name}">${label}${required?' *':''}</label>${input}${err||options.hint?`<small id="${name}-hint" class="${err?'negative':''}">${err||options.hint}</small>`:''}</div>`
 }
 function errorNotice(e){
  const n=Object.keys(e).length;
  return n?`<div role="alert">${note('有 '+n+' 处填写错误，请修正标注的字段。','bad')}</div>`:''
 }
 function register(){
  const formFields=grid(field('account_id','客户编号',{max:128,placeholder:'ACME'})+field('title','商机标题',{max:200,placeholder:'输入项目名称'})+
    field('budget_incl_tax',labels.budget_incl_tax,{placeholder:'例如 360000.00',mode:'decimal',hint:'非负金额，最多两位小数。'})+field('currency','币种',{choices:{'':'请选择',CNY:'CNY（人民币）'}}))+
    field('raw_request','客户原话（可选）')+field('message_id','原话编号（可选）',{max:128,placeholder:'录入原话后可填写，留空自动生成'})+
    '<div class="row">'+action('创建商机','acc-create','check')+btn('取消','acc-cancel')+'</div>';
  return {sub:'登记客户、商机标题与预算，创建后可继续录入需求。',tools:back(),
   body:split(panel('商机信息',pad(errorNotice(errors)+formFields),'<span class="muted">* 为必填项</span>'),
    tip('','试填一笔商机','填入 ACME 的合成样例。创建后核对园区数量，再生成方案和报价。',btn('填入样例','acc-fill','copy'))+
    panel('登记范围',pad(line('负责人','sales_1')+line('可选客户','ACME')+line('原话可见范围','仅负责人')+note('仅在本次演示中保留，刷新后清空。请勿输入真实客户资料。'))))};
 }
 function stage(r){
  const deal=ledgers.get(r.id);
  if(deal?.quote&&ready(deal)){
   const status=deal.status;
   if(status==='待审批')return ['待审批','warn',6,'查看审批'];
   if(status==='已批准'||status==='已交付')return [status,'good',7,status==='已批准'?'申请交付':'查看交付'];
   if(status==='已驳回'||status==='已过期')return [status,'bad',13,'修订报价'];
   return ['报价草稿','',4,'继续报价']
  }
  if(r.edited)return ['待确认','warn',19,'核对需求'];
  if(deal?.confirmed){
   if(deal.planned)return ['已有方案','',12,'核验方案'];
   return ['需求已确认','good',r.id==='OP-001'?3:19,'查看需求']
  }
  return [r.rev?'需求草稿':'待录入',r.rev?'warn':'',r.id==='OP-001'?3:19,'录入需求']
 }
 function listing(history){
  const rows=history||!filter||filter==='ACME'?[...items,orig()]:[];
  const visible=rows.slice(offset,offset+20);
  const controls=history?'<span class="row">'+ico('building-2')+' ACME</span>':`<div class="row acc-filter"><input type="search" name="acc-query" aria-label="按客户编号筛选" placeholder="输入客户编号" maxlength="128" value="${esc(query)}">${btn('筛选','acc-filter','search')}${filter?btn('清除筛选','acc-clear','','quiet'):''}</div>`;
  const data=visible.map(r=>{
   const source=r.id==='OP-001',[status,tone,next,label]=stage(r);
   const detailAction=source?'go2':'acc-open-'+r.id;
   const links=btn('查看',detailAction,'','quiet')+btn('进度','acc-progress-'+r.id,'','quiet')+(source?btn('核对需求','go3','','quiet'):'')+
    (next!==3?btn(label,'acc-next-'+r.id,'','quiet'):'');
   const progress=badge(status,tone)+(r.rev?'<small>需求 V'+r.rev+'</small>':'');
   return [`<strong>${esc(r.title)}</strong><small>${r.id}</small>`,'ACME',cash(r.budget_incl_tax),progress,esc(r.message_id||'—'),r.created,
    '<div class="row"'+(source?' data-origin="OP-001"':'')+'>'+links+'</div>']
  });
  const list=data.length?table(['商机 / 编号','客户','含税预算（元）','当前进度','原话编号','创建时间（UTC）','操作'],data,'acc-table'):
    pad(note('未找到可见商机。请检查客户编号或清除筛选。')+'<div class="row">'+btn('显示全部商机','acc-clear','rotate-ccw')+'</div>');
  const footer=`<div class="bottom between"><span>共 ${rows.length} 条记录${rows.length>20?'，每页 20 条':''}</span><div class="row">${offset?btn('上一页','acc-prev'):''}${rows.length>offset+20?btn('下一页','acc-next'):''}</div></div>`;
  return {sub:history?'ACME 在本人负责范围内的商机，按创建时间倒序排列。':'仅显示本人负责的商机，按创建时间倒序排列。',tools:(history?back():'')+newButton(),
   body:panel(history?'客户 ACME':filter?'筛选结果':'全部商机',list+footer,controls)+(history||!rows.length?'':'<div class="acc-history between"><span class="row">'+ico('building-2')+' ACME</span>'+historyButton()+'</div>')};
 }
 function nextActions(){
  if(s.quote){
   const [,,next,label]=stage(selected);
   return action(label,'go'+next,icons[next])+([4,6,7].includes(next)&&s.status!=='已交付'?btn('试算修订','go13','calculator'):'')
  }
  if(s.confirmed&&!selected.edited)return s.planned?action('继续核验方案','go12','boxes'):action('生成部署方案','plan','boxes');
  return btn('保存草稿','acc-save','file-text')+action('确认需求','acc-confirm','check')
 }
 function detail(){
  const r=selected,choices={'':'待核对',true:'需要',false:'不需要'};
  const edited=r.edited||r.saved&&JSON.stringify({fields:r.fields,confirmed:r.confirmed})!==r.saved;
  const status=edited?'待确认':r.rev?'V'+r.rev+(s.confirmed?' 已确认':' 草稿'):'尚未录入';
  const summary=panel('商机信息',pad(line('客户','ACME')+line('负责人','sales_1')+line('建档预算（含税）',cash(r.budget_incl_tax))+
    line('当前需求','<span id="acc-state">'+badge(status,s.confirmed?'good':'')+'</span>')+line('报价',s.quote?'V'+s.rev+' '+s.status:'未生成')+historyButton()));
  const quote=panel('客户原话',pad(`<p class="quote acc-text">${esc(r.raw_request||'该商机未登记原话。')}</p>`+(r.message_id?line('原话编号',esc(r.message_id)):'')),'<span class="muted">仅负责人可见</span>');
  const missing=r.missing.length&&!Object.keys(r.errors).length?note('上次草稿待补充'+r.missing.map(k=>labels[k]).join('、')+'。请向客户核实后再确认。','warn'):'';
  const inputs=grid(field('site_readers',labels.site_readers,{placeholder:'例如 80, 80, 80',hint:'按园区逐个填写，以逗号分隔。'})+field('readers_total','读头总数（可选）',{mode:'numeric'})+
    field('budget_incl_tax',labels.budget_incl_tax,{mode:'decimal'})+field('currency','币种',{choices:{'':'待核对',CNY:'CNY（人民币）'}})+
    field('needs_platform',labels.needs_platform,{choices})+field('needs_install',labels.needs_install,{choices})+
    field('discount_requested',labels.discount_requested,{mode:'decimal',hint:'填 8 表示优惠 8%，范围 0–10。'})+(r.message_id?field('reference','原话依据（可选）',{choices:{'':'不关联',...labels},hint:'选择当前原话支持的字段。'}):''));
  const buttons='<div class="row" id="acc-actions">'+nextActions()+'</div>';
  const example=!s.quote&&!s.confirmed&&r.raw_request===req?btn('填入需求样例','acc-example','copy','quiet'):'';
  const hint=s.quote?note(s.status==='已交付'?'已交付。需求和报价快照只读。':'已生成报价。需求快照只读，调整优惠请前往试算修订。'):
   edited?note('当前编辑尚未保存，请重新确认需求。'):s.confirmed?note('需求 V'+r.rev+' 已确认。'+(s.planned?'请继续核验部署方案。':'可根据各园区数量生成部署方案。'),'good'):
   note('请核对客户原话，确认需求后再生成方案。缺项可先保存草稿。');
  return {sub:r.id+'　/　ACME　/　sales_1',tools:back()+btn('新建商机','go17','plus'),
   body:split(panel('<span class="acc-text">'+esc(r.title)+'</span>',pad(errorNotice(r.errors)+missing+
    '<div id="acc-progress" role="status">'+hint+'</div>'+(s.confirmed?buttons+inputs:inputs+buttons)),example),quote+summary)};
 }
 function render(n){
  if(!sales())return {body:note('当前身份无权查看。','warn')};
  if(!items.length)seed();
  if(n===19){
   if(s.record)selected=s.record;
   else activateDeal(selected)
  }
  return n===17?register():n===19?detail():listing(n===18)
 }
 function markEdited(){
  selected.edited=true;
  invalidateDeal();
  if($('#acc-progress'))$('#acc-progress').innerHTML=note('当前编辑尚未保存，请重新确认需求。');
  if($('#acc-actions'))$('#acc-actions').innerHTML=nextActions();
  if($('#acc-state'))$('#acc-state').innerHTML=badge('待确认','warn')
 }
 function invoke(a){
  if(!sales()||!a.startsWith('acc-'))return;
  if(page===16||page===18){
   if(a==='acc-history'){offset=0;return go(18)}
   const target=/^acc-(open|next|progress)-(OP-\d+)$/.exec(a);
   if(target){
    const [,mode,key]=target,found=key==='OP-001'?orig():items.find(r=>r.id===key);
    if(!found)return;
    if(key==='OP-001')activateDeal(null);
    else {selected=found;activateDeal(found)}
    if(s.id===key)return go(mode==='progress'?26:mode==='next'?stage(found)[2]:key==='OP-001'?2:19);
    return
   }
   if(a==='acc-filter'){filter=query.trim();offset=0}
   if(a==='acc-clear'){query=filter='';offset=0}
   if(a==='acc-next')offset+=20;
   if(a==='acc-prev')offset=Math.max(0,offset-20);
   draw();return $('[name="acc-query"]')?.focus()
  }
  if(page===17){
   if(a==='acc-cancel'){form=blank();errors={};return go(16)}
   if(a==='acc-fill'){form=sample();errors={};return draw()}
   if(a!=='acc-create')return;
   const f=clean(form);errors=registrationErrors(f);
   if(Object.keys(errors).length){draw();return $('[aria-invalid="true"]').focus()}
   create(f);form=blank();errors={};filter=query='';offset=0;
   go(19);return toast('已创建 '+selected.id+'，请核对需求。')
  }
  if(page===19){
   if(a==='acc-history'){offset=0;return go(18)}
   if(s.quote||s.record!==selected)return;
   if(a==='acc-example'&&selected.raw_request===req){
    Object.assign(selected.fields,exampleFields);selected.errors={};markEdited();return draw()
   }
   if(!['acc-save','acc-confirm'].includes(a))return;
   save(selected,a==='acc-confirm');
   if(!Object.keys(selected.errors).length)syncDeal(selected);
   draw();
   if(Object.keys(selected.errors).length)return $('[aria-invalid="true"]').focus();
   window.scrollTo(0,0);
   if(selected.confirmed)$('#acc-actions button')?.focus();
   toast(selected.confirmed?'需求已确认':selected.missing.length?'已保存草稿，仍有待补充项。':'已保存需求草稿。')
  }
 }
 document.addEventListener('input',e=>{
  const {name,value}=e.target;
  if(!sales()||!name?.startsWith('acc-'))return;
  const k=name.slice(4);
  if(page===16&&k==='query'){query=value;return}
  const target=page===17?form:page===19&&!s.quote&&s.record===selected?selected.fields:null;
  if(target&&Object.hasOwn(target,k)){
   target[k]=value;
   if(page===19)markEdited()
  }
 });
 // Preserve the named go2 / go3 links and switch before the shell handles them.
 document.addEventListener('click',e=>{
  if(sales()&&[16,18].includes(page)&&e.target.closest('[data-origin="OP-001"] :is([data-act="go2"],[data-act="go3"])'))activateDeal(null)
 },true);
 document.addEventListener('keydown',e=>{
  if(e.key==='Enter'&&!e.isComposing&&e.target.name==='acc-query'){e.preventDefault();invoke('acc-filter')}
 });
 return {render,invoke}
})();
function accountPage(page){return accounts.render(page)}
function accountAction(a,el){return accounts.invoke(a)}
