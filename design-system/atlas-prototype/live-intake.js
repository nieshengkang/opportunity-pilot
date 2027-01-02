// Sales intake. Keep tentative edits separate from the confirmed project snapshot.
(() => {
  const pages=['16','17','18','19','09','11','03']
  const ui=()=>live.db.intake??={}
  const get=s=>document.querySelector('#workspace '+s)
  const all=s=>[...document.querySelectorAll('#workspace '+s)]
  const fmt=n=>live.money(Number(n))
  const text=(el,value)=>{ if(el)el.textContent=value }
  const put=(el,html)=>{if(el)el.innerHTML=html}
  const label=(el,s)=>{if(el){el.textContent=s;el.removeAttribute('disabled');el.classList.remove('disabled')}}
  const esc=s=>live.esc(String(s))
  const sum=arr=>arr.reduce((n,v)=>n+Number(v||0),0)
  const source=()=>live.db.message||('m-'+live.db.code.slice(3))
  const defaultForm=()=>({title:'三园区门禁项目',customer:'ACME',budget:'360000.00',
    message:'m-'+String(live.projects().length+1).padStart(3,'0'),request:original})
  const setText=(s,value)=>text(get(s),value)
  let timer
  function seed(scene){
    const x=live.db
    if(!pages.includes(catalog.find(item=>item.id===scene)?.page.slice(1)))return
    x.intake={}
    if(['D17','acctError','requestConflict'].includes(scene)){
      x.intake.form=defaultForm()
      if(scene==='acctError')Object.assign(x.intake.form,{budget:'0',message:''})
      if(scene==='requestConflict')Object.assign(x.intake.form,{message:'m-001',title:'三园区门禁项目 · 变更'})
    }
    if(scene==='acctEmpty')x.intake.query='ACME-2'
    if(scene==='noMatch')x.intake.chat='新客户希望采购一套访客登记终端。'
    if(['D09','D11','analyzing','noMatch','matched','clarification','acctDraft','missing','acctMismatch','draftConflict','uneven','requestDiscount'].includes(scene)) x.status='new'
    if(['D03','D19'].includes(scene))x.status='confirmed'
    if(['missing','clarification','acctDraft'].includes(scene))Object.assign(x,{request:shortText,sites:[0,0,0],readers:240})
    if(scene==='uneven')Object.assign(x,{sites:[79,80,81],request:original.replace('各园区 80 个','三个园区分别为 79、80、81 个')})
    if(scene==='acctMismatch')x.intake.edit={...snapshot(),a:'79',total:'240'}
    if(scene==='requestDiscount')x.intake.edit={...snapshot(),discount:'11'}
  }
  function snapshot(){
    const d=live.db
    return {a:d.sites[0]||'',b:d.sites[1]||'',c:d.sites[2]||'',total:d.readers??(sum(d.sites)||''),
      discount:d.reqDiscount??d.discount,budget:d.budget,platform:d.platform===false?'不需要':'需要',install:d.install===false?'不需要':'需要'}
  }
  function editor(host,value,labelText,change,kind='text',limit=128){
    const big=kind==='textarea',list=kind==='select'
    const input=document.createElement(big?'textarea':list?'select':'input')
    if(list)for(const opt of ['需要','待确认'])input.add(new Option(opt,opt))
    input.value=value??''
    input.setAttribute('aria-label',labelText)
    input.maxLength=limit
    if(kind==='decimal')input.inputMode='decimal'
    if(big)input.rows=3
    input.style.cssText='min-width:0; flex:1; width:100%; padding:0; color:inherit; background:transparent; border:none; font:inherit; outline:0; resize:none'
    input.onfocus=()=>host.classList.add('focus')
    input.onblur=()=>host.classList.remove('focus')
    input.oninput=()=>{change(input.value);live.save()}
    const small=host.querySelector('.minor')
    host.replaceChildren(input)
    if(small&&kind==='decimal')host.append(small)
    const tag=host.parentElement.querySelector('label')
    if(tag){input.id='intake-'+all('.formitem').indexOf(host.parentElement);tag.htmlFor=input.id}
    return input
  }
  function installStyle(){
    if(document.getElementById('intake-style'))return
    const style=document.createElement('style')
    style.id='intake-style'
    style.textContent=`
      #workspace .intake-table {min-height:0;max-height:425px;overflow:auto;margin-top:20px}
      #workspace .intake-table th{position:sticky;top:0;z-index:1}
      #workspace .intake-table tbody tr:hover{background:#f3f8ff;cursor:pointer}
      #workspace .intake-table td{overflow-wrap:anywhere}
      #workspace .intake-original {max-height:214px;overflow:auto;overflow-wrap:anywhere;white-space:pre-wrap}
      #workspace:has(.intake-original) .info-line span:last-child {overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:360px}
      #workspace:has(.intake-original) .footer .minor {overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:370px}
      #workspace .intake-error{margin-top:-4px;color:#b83627;font-size:13px}
    `
    document.head.append(style)
  }
  function listing(){
    const history=pn==='18',x=ui(),hidden=id==='other'
    const field=get('.paper .control')
    const term=history?live.db.customer:x.query||''
    const search=editor(field,term,'客户编号',v=>x.search=v)
    search.placeholder='输入客户编号'
    field.insertAdjacentHTML('beforeend',I('search'))
    search.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();click('查询')}}
    const listBox=get('.paper .box')
    const visible=hidden?[]:live.projects().filter(o=>!term||o.customer.toLowerCase()===term.toLowerCase())
    const status={new:'未报价',confirmed:'待报价',draft:'草稿',review:'审批中',approved:'已通过',rejected:'已驳回',expired:'已过期',delivered:'已交付',revoked:'已撤销',superseded:'已替换'}
    while(listBox.children.length>2)listBox.lastElementChild.remove()
    if(hidden)get('.hero button.primary')?.remove()
    if(!visible.length){
      listBox.insertAdjacentHTML('beforeend',empty('search',hidden?'当前身份下暂无商机':'未找到匹配的商机',hidden?'只展示当前工作区内由你负责的商机。':'请核对客户编号，或清除筛选条件。',hidden?'返回工作台':'清空筛选'))
      return
    }
    const values=visible.map(o=>[esc(o.title)+sub(esc(o.code)),esc(o.customer),'¥ '+fmt(o.budget),
      o.status==='new'?badge('待确认','amber'):badge('已确认','green'),badge((['new','confirmed'].includes(o.status)?'':'V'+o.v+' ')+(status[o.status]||'待处理'),o.status==='rejected'?'red':''),
      link('查看详情')])
    listBox.insertAdjacentHTML('beforeend','<div class="intake-table">'+sheet(['商机名称','客户编号','预算（含税）','需求状态','报价进度','操作'],values,[25,15,18,14,15,13])+'</div>'+
      '<div class="padTop spread">'+sub('共 '+visible.length+' 条记录')+badge('1')+'</div><div class="bottom">'+assist('pilot',history?'同一客户的项目分别管理':'从客户原话开始','选择商机查看详情，或新建一笔商机。','新建商机',120)+'</div>')
    all('tbody tr').forEach((tr,i)=>{
      tr.dataset.opportunity=visible[i].code
      tr.onclick=e=>{if(!e.target.closest('.a-link')){e.stopPropagation();openProject(visible[i].code)}}
    })
  }
  function openProject(code){
    live.select(code)
    live.go(live.db.status==='new'?'acctDraft':'D19')
  }
  const createKeys=['title','customer','budget','message','request']
  function creation(){
    const form=ui().form??=defaultForm()
    all('.formitem').forEach((item,i)=>{
      const k=createKeys[i]
      item.querySelector('.ctrlerr')?.remove()
      const host=item.querySelector('.control')
      host.classList.remove('invalid')
      const name=item.querySelector('label')
      if(k==='message')text(name,'原话编号（选填）')
      const input=editor(host,form[k],name.textContent,v=>{
        form[k]=v;host.classList.remove('invalid');item.querySelector('.intake-error')?.remove()
      },k==='request'?'textarea':k==='budget'?'decimal':'text',[200,128,19,128,4000][i])
      if(k==='message')input.placeholder='留空自动生成'
    })
    setText('.formitem + .notice p','此处演练三园区门禁项目，含统一平台与安装服务。请只使用模拟数据。')
    if(id==='acctError')error(2,'请输入大于 0 的金额')
  }
  function error(i,message){
    const node=all('.formitem')[i]
    node.querySelector('.control').classList.add('invalid')
    const tip=document.createElement('span')
    tip.className='intake-error';tip.role='alert';tip.textContent=message
    node.append(tip)
  }
  function create(){
    const x=ui(),f=Object.fromEntries(Object.entries(x.form).map(([k,v])=>[k,v.trim()]))
    all('.intake-error').forEach(el=>el.remove())
    const issues=[!f.title&&'请输入商机名称',!f.customer&&'请输入客户编号',(!validBudget(f.budget))&&'请输入大于 0、最多两位小数的金额',f.message&&!/^[a-z0-9_.:-]+$/i.test(f.message)&&'请使用英文字母、数字或 _ . : -',!f.request&&'请录入本次演练的客户原话']
    issues.forEach((s,i)=>{if(s)error(i,s)})
    if(issues.some(Boolean)){all('.formitem')[issues.findIndex(Boolean)].querySelector('input,textarea').focus();return}
    const budget=Number(f.budget)
    const parts=f.request.match(/(?:分别为|分别安装|分别是|分别|分布为)\s*(\d+)\s*[,，、/]\s*(\d+)\s*[,，、/]\s*(\d+)/)
    const each=f.request.match(/(?:各园区|每个园区|每园区)\s*(?:安装|配置)?\s*(\d+)\s*个?/)
    const sites=parts?parts.slice(1).map(Number):each?Array(3).fill(Number(each[1])):[0,0,0]
    const totalPattern=/(?:共装|一共|合计|总计|共需|总数为|共)\s*(\d+)\s*(?:个|台)?\s*(?:门禁)?读头/
    const readers=Number(f.request.match(totalPattern)?.[1]||sum(sites)||f.request.match(/(\d+)\s*(?:个|台)?\s*(?:门禁)?读头/)?.[1])||''
    const discount=f.request.match(/(?:折扣|优惠)\s*([\d.]+)%/)?.[1]??(f.request.includes('九二折')?'8':'')
    delete x.form
    const project=live.create({...f,budget,sites,readers,discount:8,status:'new'})
    project.message=f.message||source()
    project.intake={edit:{...snapshot(),total:readers,discount,
      platform:/不需要.{0,4}平台/.test(f.request)?'待确认':/平台/.test(f.request)?'需要':'待确认',
      install:/不需要.{0,4}安装/.test(f.request)?'待确认':/安装/.test(f.request)?'需要':'待确认'}}
    live.go('D11')
    live.msg('商机已建档，请核对需求')
  }
  function validBudget(v){return /^(0|[1-9]\d{0,15})(\.\d{1,2})?$/.test(v)&&Number(v)>0}

  function chat(){
    const x=ui(),d=live.db
    const input=editor(get('.textbox'),x.chat??d.request,'客户原话',v=>x.chat=v,'textarea',4000)
    input.readOnly=id==='analyzing'||id==='matched'
    text(all('.paper .stack .row .badge')[1],'含税预算 '+fmt(d.budget)+' 元')
    if(id==='matched'){
      text(all('.box .info-line span:last-child').at(-1),'¥ '+fmt(d.budget))
      if(x.chat!==undefined&&x.chat!==d.request)setText('.paper .box:nth-child(2) .notice p','按编号或项目名称匹配。确认后核对已存原话，不覆盖原记录。')
    }
    if(id==='analyzing')timer=setTimeout(()=>{
      if(id!=='analyzing'||live.db!==d)return
      const value=x.chat??d.request
      const match=live.projects().find(o=>value.includes(o.code))||
        (d.request===value.trim()?d:live.projects().find(o=>value.trim()===o.request||value.includes(o.title)))
      if(match){
        live.select(match.code)
        ui().chat=value
      }
      live.go(match?'matched':'noMatch')
    },1250)
  }
  function rawQuote(){
    const el=get('.quoteText')
    el.classList.add('intake-original')
    put(el,esc(live.db.request).replace(/(\d+\s*个读头|各园区\s*\d+\s*个|九二折)/g,'<mark>$1</mark>'))
  }
  function analyze(){
    rawQuote()
    const d=live.db,e=ui().edit??snapshot()
    const distributed=[e.a,e.b,e.c].every(Boolean)
    const raw=d.request===original&&e.a==80&&e.b==80&&e.c==80&&e.total==240&&e.budget==360000&&e.discount==8
    const need=[!distributed,!e.total,!e.budget,false,e.platform==='待确认',e.install==='待确认',String(e.discount)==='']
    const values=[[e.a,e.b,e.c].join(' / '),e.total+' 个',fmt(e.budget),'人民币',e.platform,e.install,'优惠 '+e.discount+'%']
    all('tbody tr').forEach((tr,i)=>{
      if(need[i])put(tr.cells[1],badge('待追问','amber'))
      else text(tr.cells[1],values[i])
      if(need[i]||!raw)text(tr.cells[2],need[i]?'未提及':'请核对原话')
    })
    const missing=need.filter(Boolean).length
    if(!raw)setText('.box .sheet thead th:last-child','核对依据')
    text(get('.box .panel-title .badge'),(7-missing)+' / 7 项')
    if(missing){
      label(get('.hero button.primary'),'补录需求')
      setText('.notice strong','还有 '+missing+' 项信息待核对')
      setText('.miniArt h3','建议追问')
      setText('.miniArt p',distributed?'请确认未提及的字段后，再继续选型。':'请问三个园区分别安装多少个读头？')
    }else{
      if(!formCheck(e).invalid.length)setText('.miniArt p','优惠 '+e.discount+'% 等同按原价的 '+Number((100-Number(e.discount)).toFixed(4))+'% 计算。')
      else{setText('.miniArt h3','需要核对');setText('.miniArt p',formCheck(e).message)}
    }
    if(!['new','confirmed'].includes(d.status)){
      label(get('.box .footer .a-link'),'查看需求')
      label(get('.hero button.primary'),'查看需求')
      setText('.notice strong','已确认的需求只读')
      setText('.notice p','此商机已生成报价，可查看原始需求与当前报价。')
    }
  }
  function detail(){
    const d=live.db,draft=d.status==='new',edit=draft&&ui().edit||snapshot()
    rawQuote()
    const strong=all('.metric strong')
    text(strong[1],(edit.total||'待确认')+(edit.total?' 个':''))
    text(strong[2],Number(edit.budget)?'¥ '+fmt(edit.budget):'待确认')
    const left=get('.paper .box .stack')
    const right=all('.paper .box')[1]
    text(right.querySelectorAll('.info-line span:last-child')[3],'¥ '+fmt(d.budget))
    if(!draft){
      const rows=left.querySelectorAll('.info-line span:last-child')
      text(rows[0],d.sites.map((n,i)=>'ABC'[i]+'　'+n+' 个').join('　/　'))
      text(rows[3],(d.reqDiscount??d.discount)+'%')
    }else{
      label(get('.hero button.primary'),'补充需求')
      const tip=left.querySelector('.notice')
      if(tip&&edit.a&&edit.b&&edit.c){
        text(tip.querySelector('strong'),'尚有需求待确认')
        text(tip.querySelector('p'),'请核对原话，补齐所需信息。')
      }
    }
  }
  function formCheck(data){
    const fields=['a','b','c','total','discount','budget']
    const v=Object.fromEntries(fields.map(k=>[k,String(data[k]??'').trim()]))
    const values=[v.a,v.b,v.c]
    const missing=[],invalid=[]
    for(const key of fields){
      if(!v[key])missing.push(key)
      else if(key==='budget'?!validBudget(v[key]):key==='discount'?!/^\d+(\.\d{1,2})?$/.test(v[key])||Number(v[key])>10:!/^\d+$/.test(v[key])||Number(v[key])<1||!Number.isSafeInteger(Number(v[key])))invalid.push(key)
    }
    let message='',title=''
    if(invalid.length){
      title='需要修正输入'
      message=invalid.includes('discount')?'折扣须在 0%–10% 之间，最多保留两位小数。':invalid.includes('budget')?'请填写有效的含税预算，最多两位小数。':'数量须为正整数。'
    }else if(values.every(Boolean)&&v.total&&sum(values)!==Number(v.total)){
      title='分项合计错误'
      message='三个园区合计 '+sum(values)+' 个，与总数 '+v.total+' 个相差 '+Math.abs(sum(values)-Number(v.total))+' 个。'
      invalid.push('a','b','c','total')
    }else if(missing.length||data.platform!=='需要'||data.install!=='需要'){
      title='需要补充信息'
      message=values.some(n=>!n)?'请确认三个园区的实际数量，不按总数自动均分。':missing.length?'请补齐总数、预算和折扣，暂不报价。':'本次演练为三园区统一平台与安装服务，请确认两项均需要。'
    }else{
      const split=values.map(v=>Math.ceil(Number(v)/20))
      title='分项合计 '+sum(values)+' 个'
      message='逐园区按 20 个读头向上取整，'+split.join(' + ')+' 共需 '+sum(split)+' 台控制器。'
    }
    return {invalid,missing,title,message,ok:!invalid.length&&!missing.length&&data.platform==='需要'&&data.install==='需要'}
  }
  const editKeys=['a','b','c','total','discount','budget','currency','platform','install']
  function updateForm(){
    const e=ui().edit,info=formCheck(e)
    const {invalid,missing,title,message,ok}=info
    const box=get('.paper .box:nth-child(2)')
    const old=box.querySelector('.notice')
    old.outerHTML=note(title,message,invalid.length?'red':ok?'green':'amber')
    all('.formitem .control').forEach((el,i)=>{
      const k=editKeys[i]
      el.classList.toggle('invalid',invalid.includes(k)||missing.includes(k))
      el.firstElementChild?.setAttribute('aria-invalid',String(invalid.includes(k)))
    })
    const submit=get('.hero button.primary')
    text(submit,invalid.length||ok?'确认需求':'保存草稿')
    submit.disabled=!!invalid.length
    submit.classList.toggle('disabled',!!invalid.length)
    put(box.querySelector('.footer .badge'),ok?'分项合计 '+sum([e.a,e.b,e.c])+' 个':'暂不报价')
    text(get('.hero .badge'),ok?'待核对':'待补充')
    get('.hero .badge')?.classList.remove('green')
  }
  function confirmation(){
    const d=live.db,x=ui(),edit=d.status==='new'||(d.status==='confirmed'&&x.editing)
    const e=edit?(x.edit??=snapshot()):snapshot()
    if(d.requirementHistory?.length)replaceText(get('.paper'),{'需求 V1':'需求 V'+(1+d.requirementHistory.length)})
    rawQuote()
    setText('.miniArt p','按客户确认的数量逐园区核算，不能根据总数自动均分。')
    all('.formitem').forEach((item,i)=>{
      const k=editKeys[i]
      const host=item.querySelector('.control')
      if(k==='currency')return
      host.classList.remove('invalid')
      host.classList.toggle('read',!edit)
      const select=['platform','install'].includes(k)
      if(!edit){
        text(host,k==='budget'?fmt(e[k]):e[k]+(i<4?' 个':k==='discount'?'%':''))
        return
      }
      editor(host,e[k],item.querySelector('label').textContent,value=>{
        e[k]=value
        updateForm()
      },select?'select':'decimal',20)
    })
    if(edit){
      put(get('.hero .action'),btn('返回商机')+btn('确认需求','primary'))
      updateForm()
    }else{
      put(get('.hero .action'),btn(d.status==='confirmed'?'新建需求版本':'查看报价')+btn('核对部署方案','primary'))
      const result=formCheck(e)
      get('.notice').outerHTML=note('需求核对完成',result.message,'green')
      setText('.paper .box:nth-child(2) .footer .badge','分项合计 '+sum(d.sites)+' 个')
      text(get('.hero .badge'),'已确认')
    }
  }
  function commit(){
    const x=ui(),d=live.db,e=x.edit
    if(!e||!['new','confirmed'].includes(d.status)){live.go('D03');return}
    const result=formCheck(e)
    if(result.invalid.length){live.msg(result.message);return}
    if(!result.ok){
      if(d.status!=='confirmed')d.status='new'
      live.save();live.msg('草稿已保留，补齐信息后才可报价')
      return
    }
    if(d.status==='confirmed')d.requirementHistory=[...(d.requirementHistory||[]),snapshot()]
    d.sites=[e.a,e.b,e.c].map(Number)
    d.budget=Number(e.budget)
    d.discount=d.reqDiscount=Number(e.discount)
    d.readers=Number(e.total)
    d.status='confirmed'
    d.release=d.kb.release
    delete x.edit
    delete x.editing
    live.go('D12')
    live.msg('需求已确认，已按园区核算设备数量')
  }

  function paint(){
    clearTimeout(timer)
    if(!pages.includes(pn))return
    installStyle()
    const d=live.db
    if(['03','11','09','19'].includes(pn)){
      replaceText(get('.paper'),{'m-001':source()})
      replaceText(get('.hero'),{'m-001':source()})
    }
    if(pn==='19'&&((d.status==='new')!==(id==='acctDraft'))){
      const key=id
      id=d.status==='new'?'acctDraft':'D19'
      sales()
      id=key
      replaceText(get('.paper'),{'m-001':source(),'OP-001':d.code,'ACME':d.customer,'三园区门禁项目':d.title})
      replaceText(get('.hero'),{'OP-001':d.code,'ACME':d.customer,'三园区门禁项目':d.title})
    }
    ;({'03':confirmation,'09':chat,'11':analyze,'16':listing,'18':listing,'17':creation,'19':detail})[pn]()
  }
  function click(t,el){
    if(!pages.includes(pn))return false
    const x=ui(),d=live.db
    switch(t){
      case '清空筛选':
      case '查询':
        if(id==='other'){live.msg('当前身份下暂无可见项目');break}
        x.query=t==='查询'?get('.paper .control input').value.trim():''
        live.go('D16');break
      case '查看详情':openProject(el?.closest('tr')?.dataset.opportunity||d.code);break
      case '新建商机':
        if(id==='other'){live.msg('请先回到销售工作台');break}
        if(pn==='09')x.form={...defaultForm(),request:x.chat??d.request}
        live.go('D17');break
      case '创建商机':create();break
      case '查看首次结果':
        openProject(live.projects()[0].code);break
      case '返回编辑':live.go('D17');break
      case '返回商机列表':
      case '取消':live.go('D16');break
      case '返回商机':openProject(d.code);break
      case '客户历史':live.go('D18');break
      case '查看原话':live.go('D11');break
      case '手动选择商机':live.go('D16');break
      case '取消识别':
      case '重选':
      case '返回会话':live.go('D09');break
      case '识别商机':
        if(!(x.chat??d.request).trim())live.msg('请先输入客户原话')
        else live.go('analyzing')
        break
      case '确认关联':
        live.go('D11')
        if(x.chat!==undefined&&x.chat!==d.request)live.msg('已定位到商机，核对建档原话。新消息不会覆盖原有记录。')
        break
      case '补充需求':
      case '补录需求':
      case '补录分布':
      case '核对并确认':
      case '查看需求':
      case '返回核对':
      case '编辑草稿':
        if(d.status==='confirmed'&&t==='编辑草稿')x.editing=true
        live.go('D03');break
      case '读取最新版本':delete x.edit;live.go('D03');live.msg('已读取最新草稿，请核对后确认');break
      case '新建需求版本':
        if(d.status==='confirmed'){x.editing=true;live.go('D03')}
        else live.msg('该版本已用于报价，请新建商机演练其他需求')
        break
      case '确认需求':
      case '保存草稿':commit();break
      case '核对部署方案':
      case '生成部署方案':live.go('D12');break
      case '查看报价':live.go('D04');break
      default:return false
    }
    return true
  }
  window.liveIntake={paint,click,seed}
})()

