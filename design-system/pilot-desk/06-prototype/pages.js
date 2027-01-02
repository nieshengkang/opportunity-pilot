const jump=(n,t=names[n],cls='')=>btn(t,'go'+n,icons[n],cls);
const action=(t,a,i='')=>btn(t,a,i,'primary');
const tip=(pose,title,text,buttons='')=>`<section class="coach"><div>${pilot(pose)}<h2>${ico('sparkles')}${title}</h2><p>${text}</p></div>${buttons}</section>`;
const evidence=(i=0)=>`<div class="stack"><h3>${i?'多园区部署说明':'门禁设备选型手册'}</h3><p class="muted">${i?'D2@1　第 2 页 第 3 段':'D1@2　第 4 页 第 2 段'}</p><p>${i?'统一管理项目按一套平台授权，安装调试按整个项目计一次。':'每台控制器最多接入 20 台读头。各园区独立配置，控制器数量分别向上取整后相加。仅有读头总数时须追问各园区数量，不可假设平均分配。'}</p>${line('发布版本','K1')}${line('访问范围',sales()?'本租户 / 本人商机':'本租户 / 受派快照')}</div>`;
const rolesList=()=>Object.keys(roles).map((r,i)=>`<button type="button" class="listitem" data-act="as-${r}"><span class="avatar">${roles[r][0]}</span><span>${roles[r]}　${r}<small>${limits[i]}</small></span>${r===s.role?badge('当前身份'):ico('chevron-right')}</button>`).join('');
function quoteTable(c){
 return table(['产品 / 服务','数量','未税单价','折后未税','税额','含税小计'],c.rows.map(r=>[product(r.i),r.qty+' '+units[r.i],money(r.price),money(r.net),money(r.tax),`<b>${money(r.gross)}</b>`]),'money');
}
function totals(c){
 return `<div class="totals">${line('未税原价',yen(c.sub))}${line(`折扣优惠（${s.disc}%）`,'− '+yen(c.sub-c.net))}${line('折后未税',yen(c.net))}${line('税额（13%）',yen(c.tax))}<div class="between final"><b>含税总计</b><strong>${yen(c.gross)}</strong></div></div>`;
}
const room=c=>`<span class="${c.room>=0?'positive':'negative'}">${c.room>=0?'余量 ':'超出 '}${yen(c.room<0n?-c.room:c.room)}</span>`;
function distribution(c){
 const pct=i=>(c.rows[i].gross*100/c.gross).toFixed(1);
 return panel('报价构成',`<div class="dist"><div class="bargraph">${c.rows.map((r,i)=>`<span class="key k${r.i}" style="flex:${c.rows[i].gross}"></span>`).join('')}</div>
 ${c.rows.map((r,i)=>`<div class="legend"><span><i class="key k${r.i}"></i>${goods[r.i]}</span><b>${money(c.rows[i].gross)}</b><span>${pct(i)}%</span></div>`).join('')}</div>`,'<span class="muted">含税 / 元</span>');
}
function quote(c){
 if(s.guard){
  const price=s.guard==='price';
  return {body:split(panel('送审检查',pad(line('当前报价','V'+s.rev)+line('价表','PL-01')+line('已创建任务','0 项')+note(price?'价表已过期。请等待有效价表并重新核价。':'未找到符合条件的受派成员。请联系管理员核对岗位。','bad'))),tip('pause',price?'等待有效价表':'等待岗位配置','已保留草稿。修复前不会生成审批任务。',btn('模拟恢复并重查','recoverGuard','refresh-cw')))};
 }
 const usage=c.budget?100*c.gross/Number(c.budget):null;
 const can=s.status==='草稿',approved=s.status==='已批准'||s.status==='已交付';
 return {tools:jump(13,'折扣试算')+btn('预览报价','preview','eye')+(can?btn('提交审批','submit','send','primary',c.room<0):jump(approved?7:6,approved?'查看交付':'审批进度','primary')),
 body:split(panel('报价明细',quoteTable(c)+`<div class="sum"><div class="source"><h3>${ico('file-check-2')}计价依据</h3>${line('价表','PL-01')}${line('知识版本','K1')}${btn('查看选型依据','cite0','book-open','quiet')}</div>${totals(c)}</div>
 <div class="bottom between">${c.room<0?note('超出预算，调整折扣后再送审。','bad'):`<span class="row">${ico('shield-check')} ${can?'所需审批':'审批岗位'}　${s.disc>5?'技术、财务':'技术'}</span>`}
 ${jump(5,'版本比较','quiet')}</div>`,`<div class="row"><span class="muted">人民币 / 元</span>${btn('折扣 '+s.disc+'%','go13','percent')}</div>`),
 panel('项目预算',`<div class="budget"><div class="between"><strong>${yen(c.budget)}</strong>${badge(room(c),c.room>=0?'good':'bad')}</div><progress aria-label="预算使用率" value="${Math.min(1,(usage??100)/100)}" max="1"></progress><div class="between muted"><span>已用 ${yen(c.gross)}</span><span>${usage===null?'零预算':usage.toFixed(2)+'%'}</span></div></div>`)+
 distribution(c)+tip('', '报价助手',s.disc===10?'已达样例折扣上限，可对比其他折扣。':`折扣改为 10% 后，含税总价将减少 <b>${yen(c.gross-calc(10).gross)}</b>。`,`<div class="row">${btn('对比折扣','trial10','calculator')}${btn('计算依据','formula','','quiet')}</div>`))};
}
function trial(c,compare){
 const prev=s.history.at(-1),old=compare&&prev?calc(prev.disc):c,next=compare&&prev?c:calc(s.trial);
 const left=compare&&prev?'V'+prev.rev+' / '+prev.disc+'%':'当前 '+s.disc+'%';
 const right=compare&&prev?'V'+s.rev+' / '+s.disc+'%':'试算 '+esc(s.trial)+'%';
 const diff=v=>(v>0?'+':'')+money(v);
 const delta=next?next.gross-old.gross:0;
 return {tools:jump(4,compare&&prev?'核对报价并送审':'返回报价',compare&&prev?'primary':''),body:split(panel(compare?'版本差异':'逐行试算',next?`<div class="compare">${[old,next].map((v,i)=>`<div><span>${i?right:left}</span><strong>${yen(v.gross)}</strong>${room(v)}</div>`).join('')}</div>`+
 table(['产品 / 服务',left,right,'含税差额'],old.rows.map((r,i)=>[product(r.i),money(r.gross),money(next.rows[i].gross),diff(next.rows[i].gross-r.gross)]),'money')+pad(line('含税总计变化',diff(delta)+' 元')+note(next.room<0?'超预算，不能提交审批。可保存为草稿。':`预算内，所需审批为${+(compare&&prev?s.disc:s.trial)>5?'技术和财务':'技术'}。`,next.room<0?'bad':'good')):pad(note('请输入 0 至 10 的折扣，最多四位小数。未生成报价。','bad'))),
 compare&&prev?panel('修订记录',pad(line('当前版本','V'+s.rev)+line('修订原因',esc(s.reason))+note('旧审批不继承，旧版只能查看。')+btn('模拟旧回调','late')+btn('沿用上一版折扣','restore','','',s.status==='已交付')+jump(13,'新试算'))):
 panel('折扣设置',pad(`<label>折扣率（%）<input name="trial" autocomplete="off" inputmode="decimal" value="${esc(s.trial)}" aria-invalid="${!next}"></label><div class="row">${[5,8,10].map(v=>btn(v+'%','trial'+v,'',+s.trial===v?'selected':'')).join('')}</div>`+btn('重新计算','recalc','calculator')+btn(s.status==='草稿'?'保存为新版本':'修订报价','revise','git-branch','primary',!next||s.status==='已交付')+btn('还原当前折扣','undo','','quiet')))+
 tip('inspect',compare?'版本说明':'试算说明',compare?'尚无历史修订。可预览差异，再保存新版本。':'试算不会覆盖当前版本。保存修订后需要重新审批。'))};
}
function siteTable(){
 return table(['园区','读头数量','单台容量','控制器'],s.sites.map((n,i)=>[siteName(i),esc(n)+' 个','20 个',Math.ceil(+n/20)+' 台']));
}
function review(c){
 const active=s.status==='待审批',me=s.role,tech=me==='tech_1';
 if(!s.round||!sales()&&!assigned())return {body:tip('pause','暂无待处理任务',sales()?'请先核对预算并提交报价。':'当前身份没有可处理的任务。',sales()?jump(4):btn('切换身份','roles'))};
 const can=active&&!s.yes.includes(me);
 const detail=tech?panel('配置快照',siteTable()+pad(line('控制器合计',c.rows[1].qty+' 台')+line('统一管理平台',s.platform?'1 套':'不需要')+line('安装调试',s.install?'1 项':'不需要')+line('依赖路径','门禁读头 / 控制器'+(s.platform?' / 统一管理平台':''))))+panel('选型证据',`<div class="refs">${evidence()}${s.install||s.platform?evidence(1):''}</div>`):
 panel('计价快照',quoteTable(c)+pad(line('价表 / 折扣',`PL-01 / ${s.disc}%`)+line('含税总额',yen(c.gross))+line('预算 '+yen(c.budget),room(c))+line('税额（13%）',yen(c.tax))));
 return {sub:(reviewer()?s.id+' / ':'')+`V${s.rev} / 第 ${s.round} 轮`,tools:jump(26)+(reviewer()?jump(23,'返回待办'):'')+btn('切换身份','roles','users'),body:split(detail,panel(sales()?'审批进度':'我的决定',pad(line('报价版本','V'+s.rev)+line('轮次状态',badge(s.status))+(sales()?roleIds().map(r=>line(roles[r],s.yes.includes(r)?'已同意':s.rejectedBy===r?'已驳回':active?'待处理':'已关闭')).join('')+ (s.reject?note(esc(s.reject),'bad'):'')+(active?btn('模拟轮次过期','expire'):['已批准','已交付'].includes(s.status)?jump(7,'前往交付','primary'):jump(13,'修订报价','primary')):
 can?note('请本人核对当前版本。决定提交后不可撤回。')+action('同意','approve','check')+btn('驳回','reject','','danger')+btn('模拟轮次过期','expire','','quiet'):note(s.status==='已驳回'?'本轮已驳回。'+esc(s.reject):'本轮已处理，当前快照只读。'))))+
 (sales()&&active?tip('inspect','等待人工审批','切换到受派岗位，分别核对并提交决定。',`<div class="row">${roleIds().filter(r=>!s.yes.includes(r)).map(r=>btn('切换至'+roles[r],'as-'+r,'users')).join('')}</div>`):''))};
}
function delivery(c){
 const done=s.status==='已交付',can=s.status==='已批准';
 if(s.retry&&can){
  const failed=s.retry==='failed';
  return {body:split(panel('交付申请',pad(line('报价版本','V'+s.rev)+line('含税金额',yen(c.gross))+line('审批','已批准')+line('交付包',failed?'0 个':'结果待查')+note(failed?'生成失败，当前没有可下载的文件。':'申请后连接中断，请先查询原请求结果。','warn'))),tip('pause',failed?'生成失败':'结果待确认','沿用本次请求，避免重复生成。',action(failed?'重试生成':'查询原请求','retryPackage','refresh-cw')))};
 }
 return {body:split(panel('交付清单',table(['交付内容','文件名','状态'],['报价单','部署方案','证据索引','文件清单'].map((g,i)=>[`<span class="row">${ico('file-text')}${g}</span>`,['quote.html','proposal.html','citations.csv','manifest.json'][i],done?'已生成':'待生成']))+pad(note('合成演示包仅供本地核对，不会对外发送。'))),panel('交付状态',pad(line('版本',`V${s.rev}`)+line('审批状态',s.status)+line('含税金额',yen(c.gross))+line('交付包',done?'1 个':'0 个')+
 (done?jump(24,'逐件预览')+(s.revoked?note('取件权限已撤销，无法下载。','bad'):'')+btn('下载演示包','download','download','primary',s.revoked)+btn(s.revoked?'恢复模拟授权':'模拟撤权','revoke'):can?action('申请交付','deliver','package-check')+btn('模拟报价过期','expire'):note('仅可交付当前有效且全审通过的版本。','warn')+jump(s.status==='已过期'?13:6,s.status==='已过期'?'创建修订':'核对审批'))))+(done?tip('ready','已生成演示包','重复取件复用同一版本的内容。'):''))};
}
function requirements(){
 return {tools:btn('缺项样例','missing','','',!editable()),body:split(panel('客户原话',pad(`<p class="quote">${esc(s.message)}</p>`+line('原话编号','m-001')+line('含税预算','¥360,000.00')+line('部署需求','全新部署 / 统一平台 / 安装调试')))+panel('按园区确认数量',pad(`<div class="fields">${s.sites.map((n,i)=>`<label>园区 ${'ABC'[i]}（个）<input type="text" name="site${i}" inputmode="numeric" maxlength="3" autocomplete="off" value="${esc(n)}" ${editable()?'':'disabled'}></label>`).join('')}</div><p id="siteHint" role="status"></p>`+ (editable()?action('确认并核对方案','confirmReq','check'):jump(12,'查看已确认方案')))),tip(s.confirmed?'inspect':'pause','分配规则','请确认三个园区的实际数量。每台控制器最多接 20 个读头，逐园区向上取整。',btn('查看依据','cite0'))+panel('需求状态',pad(line('读头合计','240 个')+line('确认结果',s.confirmed?'已确认':'待确认')+(editable()?btn('填入客户补充的 80 / 80 / 80','fill'):note('当前版本已锁定，仅可查看。')))))};
}
function plan(){
 const indices=parts(),qty=qtyFor(s),verified=indices.filter(i=>s.checked[i]).length;
 const rows=indices.map(i=>[product(i),qty[i]+' '+units[i],btn(i<2?'D1@2':'D2@1','cite'+(i<2?0:1),'file-search','quiet',s.stale),`<input name="check${i}" type="checkbox" aria-label="确认${goods[i]}" ${s.checked[i]?'checked':''} ${s.stale||!editable()?'disabled':''}>`]);
 const pieces=panel('逐行核验',table(['产品 / 服务','数量','依据','核对'],rows),badge(verified+' / '+indices.length,ready()?'good':''));
 const sites=panel('园区容量',`<div class="site-list">${siteTable()}</div>`,btn('核对证据','cite0','book-open','quiet'));
 const controls=line('已核对',verified+' / '+indices.length)+line('证据版本 / 范围','K1 / 本人商机')+
  (s.stale?note('资料不可定位，恢复后需要重新核对。','bad'):note(ready()?s.quote?'核验已完成。':'可生成报价，生成后锁定本次需求与方案。':'请逐项核对数量和依据，再勾选确认。',ready()?'good':''))+
  btn(s.quote?'打开方案报价':'生成报价草稿',s.quote?'go4':'createQuote','file-text','primary',!ready());
 return {tools:btn(s.stale?'恢复资料':'模拟资料失效','stale','','',!editable())+jump(26),
  sub:s.record?'需求 V'+s.reqRev+' / '+s.sites.length+' 个园区':'负责人 sales_1',
  body:split((s.record?pieces+sites:sites+pieces),panel('方案核验',pad(controls))+
   panel('配置合计',pad(line('读头 / 控制器',qty[0]+' 个 / '+qty[1]+' 台')+line('其他配置',[s.platform?'平台 1 套':'',s.install?'安装 1 项':''].filter(Boolean).join('、')||'无')))+
   tip('inspect','依据追踪','每个园区按 20 个读头一台控制器分别向上取整。',jump(20,'检索资料')))}
}
function content(){
 if(page===26)return progressPage();
 const c=calc();
 if(page===1)return {sub:'选择合成身份体验可见范围',body:split(panel('演示身份',rolesList()),panel('当前工作范围',pad(line('账号',s.role)+line('岗位',roles[s.role])+note(limits[Object.keys(roles).indexOf(s.role)])+jump(home(),'进入工作区','primary'))))};
 if(s.role==='sales_2')return {body:tip('pause','未找到可见商机','当前账号没有可查看的记录。',btn('切换演示身份','roles'))};
 if([16,17,18,19].includes(page))return accountPage(page);
 if([23,24,25].includes(page))return taskPage(page);
 if([10,14,15,20,21,22].includes(page))return {sub:[14,21].includes(page)?'独立知识变更演练':'独立样例回放',body:operations(id(page))};
 if(page===3)return requirements();
 if(page===6&&reviewer()&&!assigned())return {body:tip('pause','暂无本单受派任务','请从本人受派列表核对待办。',jump(23))};
 if(s.record&&[4,5,6,7,12,13].includes(page)&&(!s.planned||!s.quote&&page!==12)){
  const missing=!s.confirmed?'核对需求':!s.planned?'生成部署方案':'核验方案并生成报价';
  return {body:tip('inspect','下一步 · '+missing,'请先完成当前步骤。',!s.confirmed?jump(19,'核对需求','primary'):!s.planned?action(missing,'plan','boxes'):jump(12,missing,'primary'))}
 }
 if([4,5,6,7,12,13].includes(page)&&(!s.confirmed||page!==12&&!ready()))return {body:tip('pause','请先完成'+(!s.confirmed?'需求确认':'方案核验'),'确认园区数量并核对全部依据后才能报价。',jump(s.confirmed?12:3,'继续核对','primary'))};
 if(page===12)return plan();
 if(page===4)return quote(c);
 if(page===5||page===13)return trial(c,page===5);
 if(page===6)return review(c);
 if(page===7)return delivery(c);
 if(page===9)return workspace();if(page===11)return intake();
const next=nextPage();
 return {sub:'sales_1 负责的商机',tools:jump(16,'商机列表')+jump(17,'新建商机','primary'),body:split(panel(esc(titleOf(s)),pad(line('客户','ACME')+line('商机编号',s.id)+line('含税预算',yen(s.budget))+line('当前报价',c?yen(c.gross):'待核对')+line('报价状态',c?s.status:'未生成')+`<p class="quote">${esc(s.message||'未登记原话')}</p>`),badge('本人负责'))+(page===8?panel('业务入口',`<div class="links">${[2,9,3,12,4,13,5,6,7,10].map(n=>jump(n)).join('')}</div>`):''),tip('','下一步',names[next],`<div class="row">${jump(next,'继续处理','primary')}${jump(26)}</div>`)+(c?distribution(c):''))};
}

