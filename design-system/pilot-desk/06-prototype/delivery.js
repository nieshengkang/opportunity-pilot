'use strict';

// The package is local to the active demo ledger. Reuse the same bytes on preview and retrieval.
const deliveryCache=new WeakMap();
const deliveryStyle=`
:root{--ink:#14223b;--blue:#2257d8;--line:#d5deec;--sub:#52637d;--paper:#fff;--bg:#f3f6fb;--face:"Segoe UI","Microsoft YaHei",sans-serif}
*{box-sizing:border-box}
html{background:var(--bg);color:var(--ink);font:14px/1.6 var(--face);font-variant-numeric:tabular-nums}
body{margin:32px auto;background:var(--paper);border-top:5px solid var(--blue);padding:34px 42px;max-width:980px}
header,.between,footer{display:flex;justify-content:space-between;align-items:baseline;gap:12px;flex-wrap:wrap}
header{color:var(--blue);font-size:18px;font-weight:700}
small,footer,.muted{color:var(--sub);font-size:13px;font-weight:400}
h1{margin:24px 0 4px;font-size:26px;line-height:1.35;overflow-wrap:anywhere}
h2{font-size:16px;margin:24px 0 8px;break-after:avoid}
p{margin:6px 0 14px}
.scroll{overflow:auto}
table{border-collapse:collapse;width:100%;white-space:nowrap;text-align:right}
th,td{border-bottom:1px solid var(--line);padding:12px 8px}
th{background:var(--bg);border-top:1px solid var(--line);font-weight:600}
th:first-child,td:first-child{text-align:left}
.product small{display:block;font-size:11px}
.totals{width:min(100%,340px);margin:20px 0 0 auto}
.pair{margin:4px 0}
.final{font-size:17px;border-top:1px solid var(--blue);padding-top:8px;margin-top:12px}
.final strong{font-size:21px;color:var(--blue)}
footer{margin-top:36px;padding-top:12px;border-top:1px solid var(--line)}
tr,.totals,footer{break-inside:avoid}
@media(max-width:680px){body{padding:20px 14px;margin:0}h1{font-size:22px}}
@page{size:A4;margin:16mm 12mm}
@media print{
 html{background:var(--paper);font-size:9pt}
 body{margin:0;max-width:none;padding:6mm 0 0}
 h1{font-size:17pt}h2{font-size:12pt}.scroll{overflow:visible}
 small,.muted,footer{font-size:9pt}
 th,td{padding:2mm 1mm;font-size:8.5pt;white-space:normal;overflow-wrap:anywhere}
 thead{display:table-header-group}
}`;

function deliveryCitations(){
 const rows=[
  ['release_id','document_id','title','page','paragraph','quote'],
  ['K1','D1@2','门禁设备选型手册',4,2,'每台控制器最多接入 20 台读头。各园区独立配置，控制器数量分别向上取整后相加。仅有读头总数时须追问各园区数量，不可假设平均分配。']
 ];
 if(s.platform||s.install)rows.push(['K1','D2@1','多园区部署说明',2,3,'统一管理项目按一套平台授权，安装调试按整个项目计一次。']);
 const field=value=>/[",\r\n]/.test(value)?'"'+String(value).replaceAll('"','""')+'"':String(value);
 return rows.map(row=>row.map(field).join(',')).join('\r\n')+'\r\n';
}

function deliveryFiles(){
 if(!taskCanReadFiles())return;
 const cached=deliveryCache.get(s);
 if(cached&&cached.rev===s.rev&&cached.round===s.round)return cached.files;
 const c=calc(),title=titleOf(s),label=esc(s.id)+' / V'+s.rev;
 const doc=(kind,content)=>fflate.strToU8(`<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>${esc(title)} / ${kind} / ${label}</title><style>${deliveryStyle}</style></head>
<body>
<header><span>商机智航　/　${kind}</span> <small>${label}</small></header>
<h1>${esc(title)}</h1>
${content}
<footer><span>离线演示件，仅供本地核对。</span> <span>${label}</span></footer>
</body></html>`);
 const quote='<p>人民币 / 元　折扣 '+s.disc+'%　税率 13%　价表 PL-01</p>'+
  quoteTable(c).replace(/<img[^>]*>/g,'')+totals(c);
 const setup='<p>'+s.sites.length+' 个园区　读头 '+c.rows[0].qty+' 个　控制器 '+c.rows[1].qty+' 台</p>'+
  '<h2>园区配置</h2><p>每台控制器最多接入 20 个读头，各园区分别计算所需台数。</p>'+siteTable()+
  '<h2>设备与服务</h2>'+table(['产品 / 服务','数量','含税小计（元）','选型依据'],c.rows.map(r=>[
   goods[r.i],r.qty+' '+units[r.i],money(r.gross),r.i<2?'D1@2':'D2@1']))+
  '<p>含税总计 '+yen(c.gross)+'。选型依据见引用清单，知识版本 K1。</p>';
 const files={
  'quote.html':doc('报价单',quote),
  'proposal.html':doc('部署方案',setup),
  'citations.csv':fflate.strToU8(deliveryCitations())
 };
 const manifest={
  title,opportunity_id:s.id,quote_revision:s.rev,status:'DEMO',currency:'CNY',
  amount:money(c.gross),gross_total:money(c.gross).replaceAll(',',''),price_version:'PL-01',release_id:'K1',
  files:Object.entries(files).map(([filename,bytes],i)=>({
   kind:['QUOTE','PROPOSAL','CITATIONS'][i],filename,format:filename.split('.')[1],size_bytes:bytes.byteLength,
   content_type:(i===2?'text/csv':'text/html')+'; charset=utf-8'
  })),
  manifest_file:{kind:'MANIFEST',filename:'manifest.json',format:'json',content_type:'application/json; charset=utf-8'}
 };
 files['manifest.json']=fflate.strToU8(JSON.stringify(manifest,null,2)+'\n');
 deliveryCache.set(s,{rev:s.rev,round:s.round,files});
 return files;
}

function download(filename){
 if(!taskCanReadFiles())return;
 if(location.protocol!=='file:'||window.self!==window.top)return popup('全景内可预览文件',
  '<p>全景内为受限预览。请在本机双击打开 pilot.html 或 D17.html，从新建商机开始，完成审批和交付后即可下载自己的演示包。</p><p>本次输入只保留在当前页面，不会同步到本机文件。</p>',
  page===7?jump(24,'查看四份文件'):'');
 const files=deliveryFiles();
 if(filename&&!Object.hasOwn(files,filename))return;
 const bytes=filename?files[filename]:fflate.zipSync(files,{mtime:new Date(2027,0,1)});
 const a=document.createElement('a');
 a.href=URL.createObjectURL(new Blob([bytes],{type:filename?'application/octet-stream':'application/zip'}));
 a.download=filename||'DEMO-'+s.id+'-V'+s.rev+'.zip';
 try{a.click();s.downloaded=true}
 finally{setTimeout(()=>URL.revokeObjectURL(a.href),3000)}
}
