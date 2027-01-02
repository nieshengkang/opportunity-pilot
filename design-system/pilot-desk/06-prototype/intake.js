let matchTimer=0;
function stopMatch(){clearTimeout(matchTimer);matchTimer=0}
function startMatch(){
 if(matchTimer)return;
 s.matched=false;
 matchTimer=setTimeout(()=>{
   matchTimer=0;
   if(page!==9||!sales())return;
   s.matched=true;draw();$('[data-act=go11]').focus({preventScroll:true})
 },660);
 draw()
}
function workspace(){
 const guide=[
  [3,'需求确认','确认读头数量与园区分布，标出需追问的字段。'],
  [12,'部署方案','按园区核对控制器容量，查看选型依据。'],
  [13,'折扣试算','对照报价与预算，不改变现有草稿。'],
  [10,'协作回放','查看各步交接记录，演练超时和人工接管。']
 ];
 const source=panel('客户消息',pad(`<p class="quote">${esc(s.message)}</p><div class="between"><span class="muted">${esc(s.record?.message_id??'m-001')}　合成原话</span>${matchTimer?btn('取消识别','cancelMatch'):btn(s.matched?'重新识别':'识别商机','match','scan-text',s.matched?'':'primary')}</div>`),btn('切换原话样例','switchMsg','refresh-cw','quiet',!!s.record||!editable()||!!matchTimer));
 const tools=panel('本次工作区',guide.map(([n,t,d])=>`<button type="button" class="listitem" data-act="go${n}">${ico(icons[n])}<span>${t}<small>${d}</small></span>${ico('chevron-right')}</button>`).join(''));
 const result=matchTimer?`<div class="stack" aria-busy="true"><p role="status">正在匹配本人商机…</p><div class="skeleton"></div><div class="skeleton"></div></div>`:s.matched?`<h3>${esc(titleOf(s))}</h3>`+line('客户','ACME')+line('编号',s.id)+action('确认关联并分析','go11'):note('识别后将在这里列出候选商机。');
 return {sub:'从客户原话开始核对需求',body:split(source+tools,tip('','阿航助手','只在本人商机中匹配。客户和项目由销售确认。')+panel('推荐商机',pad(result)))};
}
function intake(){
 if(s.record)return {tools:jump(26),body:split(panel('客户原话',pad(esc(s.message||'该商机未登记原话。'))),panel('核对需求',pad(line('商机编号',s.id)+line('状态',s.confirmed?'已确认':'待核实')+jump(19,'查看本单需求','primary'))))};
 const missing=!s.message.includes('各园区 80 个');
 const source=panel('客户原话',pad(`<p class="quote">${esc(s.message)}</p>${btn('定位原话','source','file-search')}`));
 const rows=[['读头总数','240 个','共装 240 个'],['园区分布',missing?'待追问':'80 / 80 / 80',missing?'未提供':'各园区 80 个'],['含税预算','¥360,000.00','36 万元含税'],['部署方式','全新部署','全新部署'],['需求范围','平台与安装','统一平台和安装服务'],['折扣','8%','九二折']];
 return {tools:btn('切换原话样例','switchMsg','','',!editable()),body:split(source+panel('提取结果',table(['字段','识别结果','原文'],rows)),tip(missing?'pause':'inspect','核对提取结果',missing?'请追问每个园区分别需要多少读头。':'请销售本人核对原文后确认数量。',jump(3,'进入需求确认')))};
}

