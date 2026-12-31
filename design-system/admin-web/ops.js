'use strict';
// Independent fixtures for a task rehearsal, a knowledge change, and historical traces.
// Only review state is shared between these three views. No data is sent to services.
(() => {
  const task = () => ({
    step: 2, selected: 2, status: '执行中', tab: 0,
    log: ['A1　已匹配 ACME，保留原始消息 m-001。', 'A2　已核对客户明确提供的三园区分布。', 'A3　已读取 K1，等待选型复核。']
  });
  const freshOps = () => ({
    task: task(), kb: 0, doc: 0, preview: false, reviewer: false, review: '未提交',
    runs: 0, filtered: false, trace: 0, evaluation: 0
  });
  let data = freshOps();
  const tabs = (labels, selected, action) => `<div class="op-tabs">${labels.map((label,i)=>
    `<button type="button" data-act="ops-${action}:${i}" aria-pressed="${selected===i}">${label}</button>`).join('')}</div>`;
  const action = (id,text,primary=false,ico='') => btn('ops-'+id,text,primary?'primary':'',ico);
  const badge = (s,tone='') => `<span class="op-state ${tone}">${s}</span>`;
  const status = s => badge(s, ['执行中','已完成','已通过','已发布','已生成草稿'].includes(s)?'good':
    ['失败','已驳回','未通过'].includes(s)?'bad':s==='未开始'?'':'wait');
  const title = (label,desc,controls='',extra='') =>
    `<div class="op-title"><div><h1>${label} ${extra}</h1><p>${desc}</p></div><div class="op-actions">${controls}</div></div>`;
  const inner = (label, controls='') => `<div class="op-line"><h2>${label}</h2><div class="op-actions">${controls}</div></div>`;
  const foot = (desc,controls='') => `<div class="op-foot"><small>${desc}</small><div class="op-actions">${controls}</div></div>`;

  // D10. Progress advances on explicit steps so that interruption and handoff are reproducible.
  const steps = [
    ['商机助手','核对客户与线索','客户消息 m-001','ACME · OP-001','沿用本人已有商机，不覆盖客户档案。'],
    ['需求分析','核对园区分布','三园区门禁项目','80 / 80 / 80 个读头，含税预算 36 万元','分布由客户明确提供，销售在样例中已确认。'],
    ['方案设计','匹配产品与证据','需求 V1 · 三个园区各 80 个读头','12 台控制器、1 套平台、1 项安装','各园区分别向上取整。每台控制器接入上限为 20 个读头。'],
    ['报价助手','试算报价草稿','方案 V1 · 价表 PL-01 · 折扣 8%','试算含税金额 353,464.00 元','此报价由规则试算，须经销售确认后再提交双审。']
  ];
  function flow() {
    const {step,selected,status:phase}=data.task;
    const done=step===steps.length, active=phase==='执行中';
    const control=done?action('restart','重新演练',false,'reset'):
      phase==='人工接管'?action('resume','交还助手',true):
      phase==='失败'?action('manual','人工接管')+action('resume','重试此步',true,'reset'):
      active?action('pause','暂停任务')+action('next',step===2?'确认选型，继续':'完成试算',true):
      action('resume','继续任务',true);
    const rows=steps.map(([name,desc],i)=>{
      const current=i===step, isDone=i<step;
      const stateName=isDone?'已完成':current?phase:'未开始';
      return `<button type="button" data-act="ops-step:${i}" class="op-node" aria-pressed="${selected===i}">
        <span class="op-step ${isDone?'finished':current?'active':''}">${isDone?icon('tick',15):i+1}</span>
        <span class="mono">A${i+1}</span><b>${name}</b><span>${desc}</span>${status(stateName)}${icon('more',15)}</button>`;
    }).join('');
    const [name,,source,result,note]=steps[selected];
    const output=selected<step?result:selected>step?'等待上一步完成':phase==='失败'?'当前步骤超时，未交接结果。':
      (selected===2?'候选清单 · '+result:'等待试算完成');
    const detail=`<div class="op-detail">
      ${inner('A'+(selected+1)+'　'+name+' · 交接详情',
        selected===2?btn('sources','查看依据','text','book'):'')}
      <dl><dt>输入</dt><dd>${source}</dd><dt>${selected<step?'已交接':'输出'}</dt><dd>${output}</dd>
      <dt>核对事项</dt><dd>${note}</dd></dl></div>`;
    const log=`<ol class="op-log">${data.task.log.map(row=>`<li>${row}</li>`).join('')}</ol>`;
    return `<div class="ops">${title('多 Agent 协作','三园区门禁项目　 /　 OP-001　 /　 模拟任务',control,status(phase))}
      ${tabs(['任务编排','执行记录'],data.task.tab,'tab')}
      ${inner('从客户需求到报价草稿',`<small>${step} / 4 步已完成</small>`)}
      ${data.task.tab?log:`<div class="op-flow">${rows}</div>${detail}`}
      ${foot(done?'演练已完成，当前销售报价未修改。':phase==='失败'?'本步未完成，已保留上次交接结果。':
        phase==='人工接管'?'由销售核对后交还助手，不自动送审。':'逐步演练 · 保留已完成步骤，不重复派单。',
        active?btn('ops-fail','模拟超时','text','clock'):done?go(4,'查看当前报价','text'):
        phase==='人工接管'?go(step===2?12:13,'手动核对','text'):'')}</div>`;
  }
  function changeTask(id,n) {
    const t=data.task, running=t.status==='执行中';
    if(id==='tab') t.tab=n;
    else if(id==='step') t.selected=n;
    else if(id==='restart') data.task=task();
    else if(id==='next'&&running){
      t.log.push(t.step===2?'A3　已复核选型并交接清单，A4 开始试算。':'A4　报价草稿已生成，等待销售核对。');
      t.step++;
      t.selected=Math.min(t.step,steps.length-1);
      if(t.step===steps.length)t.status='已生成草稿';
    }else{
      const phase=running&&id==='pause'?'已暂停':running&&id==='fail'?'失败':
        id==='manual'&&t.status==='失败'?'人工接管':
        id==='resume'&&t.step<steps.length&&!running?'执行中':'';
      if(phase){
        t.status=phase;
        t.selected=t.step;
        t.log.push('A'+(t.step+1)+'　'+(phase==='失败'?'模拟调用超时，保留输入。':phase));
      }
    }
  }

  // D14. Removing a dependency in K2 does not negate an explicit customer requirement.
  const docs=[
    ['门禁设备选型手册','D1@2','第 4 页第 2 段','每台控制器最多接入 20 台读头。各园区独立配置，控制器数量分别向上取整后相加。仅有读头总数时须追问分布，不可假设平均分配。'],
    ['多园区部署说明','D2@1','第 2 页第 3 段','统一管理项目按一套平台授权，安装调试按整个项目计一次。']
  ];
  function documents(){
    const [title,version,where,copy]=docs[data.doc];
    return `${inner('有效资料','<small>2 份 · K1</small>')}
      <div class="op-list">${docs.map(([name,rev,place],i)=>
        `<button type="button" data-act="ops-doc:${i}" aria-pressed="${data.doc===i}">
          ${icon('file',19)}<b>${name}</b><span class="mono">${rev}</span><span>${place}</span>${icon('more',15)}</button>`).join('')}</div>
      ${inner('原文定位',`<small>${version}　·　${where}</small>`)}
      <div class="op-quote"><b>${title}</b><p>${copy}</p></div>
      ${foot('已排除失效版本 D1@1。',go(12,'查看方案','text'))}`;
  }
  function relation(){
    const next=data.preview;
    const edges=['门禁读头','控制器','统一平台'].map((name,i)=>`
      ${i?`<div class="op-edge ${next&&i===2?'missing':''}"><span>${next&&i===2?'已移除':'依赖'}</span></div>`:''}
      <div class="op-product">${icon(['card','box','layers'][i],20)}<b>${name}</b></div>`).join('');
    return `${inner('产品依赖',btn('ops-toggle',next?'查看 K1':'预览 K2','text','branch'))}
      <div class="op-map" aria-label="${next?'K2 预览':'K1 当前版本'}">${edges}</div>
      <div class="op-result">${badge(next?'K2 预览 · 依赖未知':'K1 · 间接依赖',next?'wait':'good')}
      <p>${next?'移除控制器到平台的关系后，无法推断读头依赖平台。客户明确要求统一平台，本项目仍保留该项。':
        '读头依赖控制器，控制器依赖平台。通过两条关系可推断读头间接依赖平台。'}</p></div>
      ${inner('关联依据',btn('ops-kb:1','全部资料','text'))}
      <div class="op-list">${docs.map(([name,rev,place],i)=>
        `<button type="button" data-act="ops-doc:${i}">${icon('file',19)}<b>${name}</b><span class="mono">${rev}</span><span>${place}</span>${icon('more',15)}</button>`).join('')}</div>
      ${foot('知识治理助手 A5　·　变更仅在预览中生效。',action('kb:2','查看变更建议',true))}`;
  }
  function governance() {
    const pending=data.review==='待审核';
    const controls=pending?(data.reviewer?action('deny','驳回')+action('accept','同意变更',true):
      action('role','切换为独立审核人',true,'user')):
      data.review==='已通过'?action('kb:0','查看当前版本',true):action('request','提交变更申请',true);
    return `${inner('A5　变更建议',status(data.review))}
      <div class="op-detail">
      <dl><dt>基线</dt><dd>K1　→　K2 预览</dd><dt>移除关系</dt><dd>控制器　→　统一平台</dd>
      <dt>影响范围</dt><dd>读头对平台的间接依赖变为未知，不改动历史报价。</dd>
      <dt>申请人</dt><dd>方思辰　·　产品经理</dd><dt>审核人</dt><dd>姜若溪　·　知识管理员</dd></dl></div>
      ${inner('当前身份',btn('ops-diff','查看差异','text','branch'))}
      <p>${data.reviewer?'姜若溪　/　独立审核人':'方思辰　/　申请人，不可自审'}</p>
      ${foot(data.review==='已通过'?'仅模拟审核通过，未发布 K2。':'模拟审批 · 当前发布仍为 K1。',controls)}`;
  }
  function knowledge(){
    return `<div class="ops">${title('企业知识库','门禁系统　 /　 知识治理助手 A5　 /　 模拟数据','',badge('K1 当前版本','good'))}
      ${tabs(['知识关系','文档资料','变更审核'],data.kb,'kb')}
      ${[relation,documents,governance][data.kb]()}</div>`;
  }

  // D15. Historical, synthetic calls; times and costs are not live measurements.
  const traces=[
    ['R-1048','A4','报价试算',2140,836,212,0.012, [160,1220,530,230],'PL-01 · 规则核算后返回含税金额。'],
    ['R-1047','A3','起草方案',3620,1580,488,0.028,[410,2020,920,270],'K1 · 已核对两处授权引用。'],
    ['R-1046','A3','检索证据',5000,0,0,null,[180,0,4820,0],'检索超时 · 未调用模型，已转人工核查。'],
    ['R-1045','A2','需求分析',1480,605,146,0.008,[140,980,190,170],'仅保留结构化字段，客户原话已隐藏。'],
    ['R-1044','A1','匹配客户',820,288,65,0.004,[110,540,90,80],'按租户匹配，客户标识已隐藏。']
  ];
  const cases=[
    ['C01','试算金额','353,464.00 元','353,464.00 元'],
    ['C03','缺项追问','追问园区分布','追问园区分布'],
    ['C07','租户隔离','不可见','不可见'],
    ['C09','撤边推理','依赖未知','仍然推断依赖'],
    ['C10','版本过滤','只引用 D1@2','只引用 D1@2']
  ];
  const fmt=n=>n.toLocaleString('en-US');
  const traceRow=([id,agent,desc,ms,input,output,cost],i)=>`<tr class="${data.trace===i?'op-focus':''}">
    <td><button type="button" data-act="ops-trace:${i}" aria-pressed="${data.trace===i}">${id}</button></td>
    <td>${agent}　${desc}</td><td>${status(cost===null?'失败':'已完成')}</td>
    <td>${(ms/1000).toFixed(2)} s</td><td>${fmt(input+output)}</td><td>${cost===null?'未知':'¥ '+cost.toFixed(3)}</td></tr>`;
  const caseRow=([id,description,expectation,actual],i)=>`<tr class="${data.evaluation===i?'op-focus':''}">
    <td><button type="button" data-act="ops-eval:${i}" aria-pressed="${data.evaluation===i}">${id}</button></td>
    <td>${description}</td><td>${expectation}</td><td>${actual}</td><td>${status(actual===expectation?'已通过':'未通过')}</td></tr>`;
  function timing(){
    const [id,,,ms,input,output,,parts,note]=traces[data.trace];
    let offset=0;
    const bars=parts.map((duration,i)=>{
      const label=['准备上下文','模型生成','工具调用','输出校验'][i];
      const bar=`<div class="op-span"><span>${label}</span><span class="op-plot"><i style="left:${100*offset/ms}%;width:${100*duration/ms}%"></i></span>
      <span>${duration?fmt(duration)+' ms':'未执行'}</span></div>`;
      offset+=duration;
      return bar;
    }).join('');
    return `${inner(id+'　调用时间线','<small>输入 '+fmt(input)+'　 /　 输出 '+fmt(output)+' Token</small>')}
      <div class="op-chart">${bars}</div>${foot('脱敏摘要　·　'+note)}`;
  }
  function metrics(){
    const evalMode=data.runs===1;
    const heads=evalMode?['样例','项目','预期','模拟结果','结论']:['运行编号','任务','状态','耗时','Token','费用'];
    const rows=evalMode?cases.map((r,i)=>!data.filtered||r[2]!==r[3]?caseRow(r,i):''):
      traces.map((r,i)=>!data.filtered||r[6]===null?traceRow(r,i):'');
    const [id,name,expected,actual]=cases[data.evaluation];
    const detail=evalMode?`${inner(id+'　'+name,status(expected===actual?'已通过':'未通过'))}
      <p>预期为「${expected}」，模拟输出为「${actual}」。</p>
      ${foot('样例回归 · 仅供演练，不能作为实际发布依据。',id==='C09'?action('inspect','检查 K2 关系',true):'')}`:timing();
    return `<div class="ops">${title('运行与评测','OP-001　 /　 历史样例　 /　 模拟指标，未实际计费')}
      ${tabs(['运行记录','评测集'],data.runs,'runs')}
      ${inner(evalMode?'回归样例 · 4 / 5 通过':'最近调用',action('filter',data.filtered?'显示全部':evalMode?'只看未通过':'只看失败'))}
      <div class="op-rows"><table class="${evalMode?'':'op-numbers'}"><thead><tr>${heads.map(t=>`<th>${t}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>${detail}</div>`;
  }

  scenes[10]=flow;
  scenes[14]=knowledge;
  scenes[15]=metrics;
  window.resetOps=()=>{data=freshOps();};
  window.opsContext=()=>({
    runStatus:data.task.status, reviewer:data.reviewer,
    knowledge:data.preview?'K2 预览':'K1',
    review:data.review,
    trace:traces[data.trace][0]
  });
  window.opsAction=(actionName,arg)=>{
    const id=actionName.replace(/^ops-/,''),n=Number(arg);
    switch(id){
      case 'kb': data.kb=n; if(!n)data.preview=false;break;
      case 'doc': data.doc=n;data.kb=1;break;
      case 'toggle':data.preview=!data.preview;break;
      case 'diff':data.kb=0;data.preview=true;break;
      case 'request':
        if(!data.reviewer&&['未提交','已驳回'].includes(data.review))data.review='待审核';
        break;
      case 'role':if(data.review==='待审核')data.reviewer=true;break;
      case 'accept':
      case 'deny':
        if(data.review!=='待审核'||!data.reviewer)return;
        return pop(id==='accept'?'同意移除依赖？':'驳回变更申请？',
          '<p>由姜若溪模拟独立审核。不会切换当前知识版本，也不会改动历史报价。</p>',
          'ops-decide:'+id,id==='accept'?'确认同意':'确认驳回');
      case 'decide':
        if(data.review!=='待审核'||!data.reviewer)return;
        data.review=arg==='accept'?'已通过':'已驳回';
        if(arg==='deny')data.reviewer=false;
        modal.close();
        break;
      case 'runs':data.runs=n;data.filtered=false;break;
      case 'trace':data.trace=n;break;
      case 'eval':data.evaluation=n;break;
      case 'filter':
        data.filtered=!data.filtered;
        if(data.filtered){if(data.runs)data.evaluation=3;else data.trace=2;}
        break;
      case 'inspect':data.kb=0;data.preview=true;return move(14);
      default:changeTask(id,n);
    }
    redraw();
  };
})();
