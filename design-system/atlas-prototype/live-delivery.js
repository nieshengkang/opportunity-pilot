// Atlas E09. Local, synthetic packages only. No upload, APIs or external delivery.
(() => {
  const files = ['quote.html','proposal.html','citations.csv','manifest.json']
  const pages = ['quoteFile','proposalFile','citationFile','manifestFile']
  const types = ['text/html','text/html','text/csv','application/json']
  const packKey = d => [d.code,d.v,d.round,d.digest,d.discount,d.release,d.budget,...d.sites].join('|')
  const canDeliver = d => d.decisions?.T === 'yes' && (Number(d.discount)<=5 || d.decisions.F==='yes')
  const db = () => live.db
  const go = to => live.go(to)
  const money = n => Number(n).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2})
  const release = d => d.release === 'K2' ? 'K2' : 'K1'
  const forFile = name => pages.includes(name) || ['completed','D24','filePrice','fileMissing','revoked','deniedFile'].includes(name)
  const blocked = ['filePrice','revoked','deniedFile']
  function record(stage,block=''){
    const d=db()
    d.delivery={v:d.v,key:packKey(d),stage,blocked:block,when:new Date().toISOString().slice(0,19)+'Z'}
  }
  // Presets never affect the parent scenario. They start at the selected checkpoint.
  function seed(name){
    if(!catalog.some(x=>x.id===name && ['D07','D24'].includes(x.page))) return
    const d=db()
    d.round=1
    d.status=({expired:'expired',rejectDelivery:'rejected',waiting:'review',obsolete:'draft'})[name] || (forFile(name)?'delivered':'approved')
    d.decisions={T:'yes',F:'yes'}
    if(name==='waiting') d.decisions={T:'yes'}
    if(name==='rejectDelivery'){d.decisions={T:'yes',F:'no'};d.reason='需调整折扣'}
    if(name==='obsolete'){
      d.versions=[{v:1,discount:8,status:'superseded',total:353464}]
      d.v=2;d.round=0;d.discount=10;d.decisions={};d.change='调整优惠至 10%'
    }
    record(forFile(name)?'completed':name, blocked.includes(name)?name:'')
  }
  function check(download=false){
    const d=db(), meta=d.delivery
    if(role!=='S') return 'deniedFile'
    if(meta?.v===d.v && meta.blocked) return meta.blocked
    const problem={expired:'expired',rejected:'rejectDelivery',revoked:'revoked',superseded:'obsolete',review:'waiting',draft:'D04'}[d.status]
    if(problem) return problem
    if(!canDeliver(d) || !['delivered','approved'].includes(d.status)) return 'D26'
    if(d.status==='delivered' && !download) return 'completed'
    if(download && d.status!=='delivered') return 'D07'
    if(meta?.v===d.v && meta.key!==packKey(d)) return 'D26'
    if(download && meta && meta.v!==d.v) return 'D26'
    if(!(d.discount>=0 && d.discount<=10 && live.calc().total<=d.budget)) return 'D04'
    return ''
  }
  function allowed(download=false){
    const error=check(download)
    if(!error) return true
    if(error!==id) go(error)
    live.msg('本次操作已停止，请核对当前版本、岗位审批和访问权限。')
    return false
  }
  function openFile(n) {
    if(n>=0 && n<4 && allowed(true)) go(pages[n])
  }
  function prepare(){
    if(!allowed()) return
    const d=db(), meta=d.delivery
    if(meta?.v===d.v && meta.stage==='uncertain'){go('uncertain');return}
    if(meta?.v!==d.v || !['generationFailed','creating'].includes(meta.stage)) record('creating')
    d.delivery.stage='creating'
    go('creating')
  }
  let timer
  function finish(){
    if(!allowed())return
    const d=db()
    if(!d.delivery || !['uncertain','creating'].includes(d.delivery.stage)) return
    d.delivery.stage='completed'
    d.status='delivered'
    go('completed')
  }
  function approvedView(){
    const d=db()
    const numbers=live.calc()
    // No arbitrary form fields, customer source message or internal review notes.
    const rows=numbers.lines.map((l,i)=>[labels[i],l.qty+' '+('个台套项'[i]),money(l.price),money(l.net),money(l.tax),money(l.total)])
    const sites=d.sites.map((n,i)=>['园区 '+String.fromCharCode(65+i),String(n)+' 个','20 个',Math.ceil(Number(n)/20)+' 台'])
    return {rows,sites,numbers}
  }
  const encode=s=>new TextEncoder().encode(s)
  function rendered(){
    const d=db(), esc=v=>live.esc(String(v))
    const {rows,sites,numbers:t}=approvedView()
    function table(head,body){
      return '<table><thead><tr>'+head.map(v=>'<th>'+esc(v)+'</th>').join('')+'</tr></thead><tbody>'+
        body.map(line=>'<tr>'+line.map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('')+'</tbody></table>'
    }
    const overview=table(['产品与服务','数量','未税单价','折后未税','税额','含税小计'],rows)+
      '<p class="total">含税合计　¥ '+money(t.total)+'</p>'
    function doc(name,body){
      return '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>'+name+' · 商机智航</title>'+
        '<style>body{color:#142c53;margin:5% auto;width:90%;max-width:1080px;font:16px/1.7 system-ui,"Microsoft YaHei",sans-serif}header{border-bottom:2px solid #2568ea;color:#225fd4}h1{margin-bottom:8px}p{color:#506886}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}th,td{padding:13px;border-bottom:1px solid #e2ecff;text-align:right}th{background:#edf5ff}th:first-child,td:first-child{text-align:left}.total{font-size:22px;font-weight:700;color:#205ad0;text-align:right}</style>'+
        '<header>商机智航　/　合成演示 · 仅用于本地体验</header><h1>'+name+'</h1><p>'+
        [d.title,d.customer,d.code,'报价 V'+d.v,'发布 '+release(d)].map(esc).join('　 /　 ')+'</p>'+body+
        '<footer>人民币 · 价表 PL-01 · 演示有效期与合成规则，非真实财务政策</footer></html>\n'
    }
    const quote=doc('项目报价单','<p>折扣 '+esc(d.discount)+'%　 /　 税率 13%</p>'+overview+
      '<p>折后未税　¥ '+money(t.net)+'　　 税额　¥ '+money(t.tax)+'</p>')
    const proposal=doc('门禁部署方案','<h2>分园区配置</h2>'+table(['园区','读头数量','单台容量','控制器'],sites)+
      '<p>每个园区独立向上取整。读头合计 '+t.qty[0]+' 个，控制器合计 '+t.qty[1]+' 台。</p><h2>产品与服务</h2>'+overview)
    const csv='release_id,document_id,title,page,paragraph,quote\r\n'+q.knowledge.documents
      .filter(x=>['D1@2','D2@1'].includes(x.id)).map(x=>[release(d),x.id,x.title,x.page,x.paragraph,x.text]
      .map(v=>/[",\r\n]/.test(v)?'"'+String(v).replaceAll('"','""')+'"':String(v)).join(',')+'\r\n').join('')
    return [quote,proposal,csv].map(encode)
  }
  async function sha(bytes){
    const digest=await crypto.subtle.digest('SHA-256',bytes)
    return Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,'0')).join('')
  }
  async function manifest(data){
    const d=db(), t=live.calc(), payload={
      schema_version:'p2-manifest-v1',status:'FORMAL',template_version:'P2-TPL-1',approval_policy_version:'P2-AP-1',
      package_id:'PKG-DEMO-'+d.code+'-'+d.v,tenant_id:'t_demo',opportunity_id:d.code,quote_id:'Q-DEMO-'+d.code,
      quote_revision:d.v,currency:'CNY',gross_total:Number(t.total).toFixed(2),generated_at:d.delivery.when,
      price_version:'PL-01',release_id:release(d),
      manifest_file:{kind:'MANIFEST',format:'json',filename:files[3],content_type:types[3]+'; charset=utf-8'}
    }
    // Demonstration fingerprint for the local approved values, independent of live commerce.
    const base=d.code==='OP-001' && d.v===1 && Number(d.discount)===8 && d.sites.join(',')==='80,80,80' && Number(d.budget)===360000 && release(d)==='K1' && d.digest==='421cf87c…'
    payload.content_hash=base?'421cf87c889c5dd2d2159612d843ee430fb12ee16d76779cbe2eb532a80ea441':await sha(encode(packKey(d)))
    payload.files=await Promise.all(data.map(async(bytes,i)=>({
      kind:['QUOTE','PROPOSAL','CITATIONS'][i],format:files[i].split('.')[1],filename:files[i],
      size_bytes:bytes.length,sha256:await sha(bytes),content_type:types[i]+'; charset=utf-8'
    })))
    const sort=(_,v)=>v && typeof v==='object' && !Array.isArray(v)?Object.fromEntries(Object.keys(v).sort().map(k=>[k,v[k]])):v
    return encode(JSON.stringify(payload,sort,2)+'\n')
  }
  async function download(n){
    if(n<0||n>3||!allowed(true)) return
    const d=db(), token=packKey(d)
    try {
      const data=rendered()
      const bytes=n===3?await manifest(data):data[n]
      if(db()!==d || token!==packKey(d) || !allowed(true))return
      const a=document.createElement('a')
      a.href=URL.createObjectURL(new Blob([bytes],{type:types[n]+';charset=utf-8'}))
      a.download=files[n]
      a.click()
      setTimeout(()=>URL.revokeObjectURL(a.href),15000)
      live.msg('已请求本地下载 '+files[n]+'，文件未外发。')
    }catch(e){
      live.msg('文件生成未完成，请在本地 Chrome 或 Edge 中重新读取。')
    }
  }

  function paint(){
    clearTimeout(timer)
    if(!['07','24'].includes(pn)) return
    const d=db()
    if(D('filePrice')){
      const back=$('#workspace .hero button')
      if(back)back.textContent='查看项目进度'
    }
    if(blocked.includes(id)) return
    if(d.status==='delivered' && !d.delivery){record('completed');live.save()}
    if(forFile(id) || ['D07','deliveryForm','generationFailed','uncertain','creating'].includes(id)){
      const to=check(forFile(id))
      if(to && to!==id){
        // No stale file content while leaving a scene reached via back/forward.
        $('#workspace').replaceChildren()
        document.querySelector('.scrim')?.remove()
        const prev=id
        queueMicrotask(()=>{if(id===prev && d===db())go(to)})
        return
      }
    }
    const {rows,sites,numbers:t}=approvedView()
    const waitingFor=d.discount>5 && d.decisions?.F!=='yes'
    const who=d.decisions?.T==='no'?'技术':'财务'
    const replaces=[
      ['353,464.00',money(t.total)],['312,800.00',money(t.net)],['40,664.00',money(t.tax)],
      ['折扣 8%','折扣 '+d.discount+'%'],['421cf87c…',d.digest || '421cf87c…'],['K1',release(d)],
      ['240 个',t.qty[0]+' 个'],['12 台',t.qty[1]+' 台'],['三园区共用一套平台授权。','本项目共用一套平台授权。'],
      ['大小为演示值','本地文件实际大小'],
      ['需调整折扣',d.reason||'需调整折扣'],['财务已驳回',who+'已驳回'],['财务驳回',who+'驳回']
    ]

    if(d.discount<=5) replaces.push(['技术与财务均已通过','技术已通过 · 本次无需财务审核'],['技术与财务均通过','技术已通过'])
    if(D('waiting')){
      const wait=waitingFor?(d.decisions?.T==='yes'?'财务':'技术与财务'):'技术'
      replaces.push(['技术已通过，等待财务审核','等待'+wait+'审核'],['财务仍在审核',wait+'仍在审核'],['等待财务决定','等待'+wait+'决定'])
    }
    for(const node of document.querySelectorAll('#workspace,.scrim')){
      const walker=document.createTreeWalker(node,NodeFilter.SHOW_TEXT)
      while(walker.nextNode()){
        const text=walker.currentNode
        let s=D('obsolete')?text.data.replace('报价 V2','报价 V1'):text.data.replace(/V1(?!\d)/g,'V'+d.v)
        for(const [before,after] of replaces) s=s.replaceAll(before,()=>String(after))
        if(s!==text.data)text.data=s
      }
    }
    if(D('quoteFile')||D('proposalFile')){
      const data=D('quoteFile')?rows:sites, tbody=$('.doc tbody')
      tbody.replaceChildren()
      for(const line of data){
        const tr=tbody.insertRow()
        for(const value of line)tr.insertCell().textContent=value
      }
    }
    if(D('manifestFile')){
      const data=rendered()
      document.querySelectorAll('.doc tbody tr').forEach((el,i)=>el.cells[2].textContent=data[i].length.toLocaleString('en-US'))
    }
    if(pages.includes(id)){
      const entries=document.querySelectorAll('#workspace .pair .box:last-child > .row.gap')
      entries.forEach((el,i)=>{
        el.tabIndex=0
        el.setAttribute('role','button')
        el.style.cursor='pointer'
        el.addEventListener('click',e=>{e.stopPropagation();openFile(i)})
        el.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();el.click()}})
      })
    }
    if(D('creating')){
      const job=d.delivery
      timer=setTimeout(()=>{if(id==='creating' && d===db() && job===d.delivery)finish()},1700)
    }
  }
  function click(text,el){
    if(!['07','24'].includes(pn))return false
    const d=db()
    switch(text){
      case '申请交付':
        if(!allowed())break
        if(['uncertain','generationFailed','creating'].includes(d.delivery?.stage) && d.delivery.v===d.v)go(d.delivery.stage)
        else go('deliveryForm')
        break
      case '取消': case '关闭': if(!D('deliveryForm'))return false; go('D07');break
      case '确认申请': case '重试生成':prepare();break
      case '查询原申请': if(D('uncertain'))finish();break
      case '查看原申请':
        live.msg('正在生成原申请的 4 份文件，请稍候。')
        break
      case '查看交付文件': case '返回文件列表': if(allowed(true))go('D24');break
      case '返回交付中心':go(d.status==='delivered'?'completed':'D07');break
      case '查看项目进度':case '查看审批进度':case '审批记录':go('D26');break
      case '核对修订条件':case '创建修订':go('reviseForm');break
      case '版本记录':case '查看版本记录':go('D05');break
      case '查看当前版本':go('D04');break
      case '返回工作台':go('D08');break
      case '核对身份':go('D01');break
      case '重试读取':openFile(0);break
      case '下载文件':download(pages.indexOf(id));break
      case '下载':case '预览':{
        const n=Array.from(document.querySelectorAll('#workspace .horizontal')).indexOf(el.closest('.horizontal'))
        if(n===0 && D('fileMissing'))live.msg('当前文件读取失败，请点击「重试读取」。')
        else if(text==='下载') download(n)
        else openFile(n)
        break
      }
      default:return false
    }
    return true
  }
  window.liveDelivery={paint,click,seed,record}
})()

