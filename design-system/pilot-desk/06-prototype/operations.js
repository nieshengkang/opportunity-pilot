// Local examples only. The knowledge preview shares its release with D14,
// while the sales evidence stays pinned to the original K1 snapshot.
let ops = (() => {
  const stepList = [
    ['商机识别', '核对客户与归属', '客户消息 m-001', 'ACME / OP-001', '关联本人已有商机，保留原话。'],
    ['需求分析', '确认园区分布', '三园区门禁项目', '每个园区 80 个读头，含税预算 36 万元', '销售已核对原话，客户明确给出了各园区数量。'],
    ['方案设计', '复核设备与依赖', '240 个读头，分属三个园区', '12 台控制器、1 套平台、1 项安装', 'K1 / D1@2 第 4 页第 2 段。每台上限 20 个读头，分园区向上取整。'],
    ['报价试算', '按行计税并汇总', 'PL-01 / 折扣 8% / 税率 13%', '含税 353,464.00 元，预算余量 6,536.00 元', '演练止于报价草稿，仍须销售确认并送审。']
  ];
  const initial = () => ({
    step: 2, focus: 2, mode: '待核对',
    log: ['A1 已关联 OP-001', 'A2 已确认园区分布', 'A3 等待销售复核选型']
  });
  let task = initial();
  const initialKb = () => ({ release: 'K1', preview: 'K1', phase: '未提交', doc: 0, log: ['K1 已生效'] });
  const kb = initialKb();
  const docs = [
    ['门禁设备选型手册', 'D1@2', '第 4 页第 2 段', '每台控制器最多接入 20 台读头。各园区独立配置，控制器数量分别向上取整后相加。仅有读头总数时须追问各园区数量，不可假设平均分配。'],
    ['多园区部署说明', 'D2@1', '第 2 页第 3 段', '统一管理项目按一套平台授权，安装调试按整个项目计一次。']
  ];
  // Timings, usage and costs are fixed examples from admin-web/ops.js.
  const runs = [
    ['R-1048', 'A4 报价试算', 2140, 836, 212, '0.012', [160,1220,530,230], '逐行计税后汇总。'],
    ['R-1047', 'A3 起草方案', 3620, 1580, 488, '0.028', [410,2020,920,270], '已核对两处授权引用。'],
    ['R-1046', 'A3 检索证据', 5000, 0, 0, null, [180,0,4820,0], '检索超时，未调用模型。已转人工核查。'],
    ['R-1045', 'A2 需求分析', 1480, 605, 146, '0.008', [140,980,190,170], '只保留结构化字段。'],
    ['R-1044', 'A1 匹配客户', 820, 288, 65, '0.004', [110,540,90,80], '客户标识已隐藏。']
  ];
  const tests = [
    ['C01','试算金额','逐行舍入后汇总','逐行舍入后汇总'],
    ['C03','缺项追问','追问园区分布','追问园区分布'],
    ['C07','租户隔离','不可见','不可见'],
    ['C09','撤边推理','依赖未知','仍然推断依赖'],
    ['C10','版本过滤','只引用 D1@2','只引用 D1@2']
  ];
  const monitor = { tests: false, filtered: false, index: 0 };
  const lookup = { term: '', doc: 0 };
  let explicitPlatform = true;
  let failedFixture = false;
  // Persist only the fixed sample ID and filter. No transaction data goes into the URL.
  function readSample() {
    if (typeof location === 'undefined') return;
    const query = new URLSearchParams(location.search);
    const selected = query.get('sample') || (failedFixture ? 'C09' : '');
    monitor.tests = tests.some(row => row[0] === selected);
    monitor.filtered = query.get('failed') === '1' || (failedFixture && !query.has('sample'));
    const rows = monitor.tests ? tests : runs;
    monitor.index = monitor.filtered ? (monitor.tests ? 3 : 2) :
      Math.max(0, rows.findIndex(row => row[0] === selected));
  }
  function writeSample() {
    failedFixture = false;
    if (typeof location === 'undefined') return;
    const url = new URL(location.href);
    const rows = monitor.tests ? tests : runs;
    if (monitor.tests || monitor.index) url.searchParams.set('sample', rows[monitor.index][0]);
    else url.searchParams.delete('sample');
    if (monitor.filtered) url.searchParams.set('failed','1');
    else url.searchParams.delete('failed');
    window.history.replaceState(window.history.state, '', url);
  }
  const act = (text, key, style = '') => btn(text, 'op-' + key, '', style);
  const pick = (text, key, current) =>
    `<button type="button" class="op-pick" aria-pressed="${current}" data-act="op-${key}">${text}</button>`;
  const details = pairs => `<dl class="op-fields">${pairs.map(([label, value]) =>
    `<dt>${label}</dt><dd>${value}</dd>`).join('')}</dl>`;
  const history = log => `<ol class="op-history">${log.slice().reverse().map((line, i) =>
    `<li><span>${String(log.length-i).padStart(2,'0')}</span>${line}</li>`).join('')}</ol>`;

  function workflow() {
    const { step, mode, focus } = task;
    const complete = step === 4;
    const blocked = mode === '已超时';
    const onHold = mode === '已暂停' || mode === '人工接管';
    const controls = complete ? act('重新演练','reset') :
      blocked ? act('人工接管','manual') + act('重试此步','resume','primary') :
      onHold ? act(mode === '已暂停' ? '继续任务' : '交还助手','resume','primary') :
      act('模拟超时','timeout','quiet') + act('暂停任务','pause') +
      act(step === 2 ? '确认选型，继续' : '完成试算','next','primary');
    const rows = stepList.map(([title, desc], i) => {
      const status = i < step ? badge('已完成','good') :
        step === i ? badge(mode, blocked ? 'bad' : 'warn') : badge('未开始');
      return `<button class="op-step" type="button" data-act="op-node${i}" aria-pressed="${i === focus}">
        <span class="op-id">A${i+1}</span><strong>${title}</strong><span class="muted">${desc}</span>${status}
      </button>`;
    }).join('');
    const [name,, source, result, reason] = stepList[focus];
    const output = focus < step ? result : focus > step ? '等待上一步完成' :
      blocked ? '本步超时，未交接结果' : focus === 2 ? '候选清单含 ' + result : '等待试算完成';
    const message = complete ? '草稿演练结束，未修改工作区报价。' : blocked ? '当前输入已保留，可重试或转人工。' :
      onHold ? '已停止交接，恢复时将从本步继续。' : `等待处理 A${step+1} 的${stepList[step][0]}。`;
    const main = panel('三园区门禁项目', `<div class="op-steps">${rows}</div>
      <div class="pad stack"><p role="status" class="${blocked ? 'note bad' : 'muted'}">${message}</p>
      <div class="row op-controls">${focus === step || complete ? controls : act('返回当前步骤','node' + step)}</div></div>`, badge(`${step} / 4 已完成`));
    const side = panel(`A${focus+1}  ${name}`, `<div class="pad stack">
      ${details([['输入',source],[focus < step ? '已交接' : '输出', output]])}
      <p class="note">${reason}</p></div>`, badge('交接详情'));
    return split(main, `<div class="stack">${side}${panel('执行记录', history(task.log), btn('断线演练','go22','','quiet'))}</div>`);
  }
  function handleTask(key) {
    if (/^node[0-3]$/.test(key)) { task.focus = +key.slice(-1); return; }
    const current = task.step;
    if (current === 4) {
      if (key === 'reset') task = initial();
      return;
    }
    const normal = current === 2 ? '待核对' : '待试算';
    if (task.mode === normal && key === 'next') {
      task.step++;
      task.mode = current === 2 ? '待试算' : '已完成';
      task.log.push(current === 2 ? 'A3 已交接清单，A4 等待试算' : 'A4 已生成演练草稿');
    } else {
      const next = task.mode === normal && key === 'timeout' ? '已超时' :
        task.mode === normal && key === 'pause' ? '已暂停' :
        task.mode === '已超时' && key === 'manual' ? '人工接管' :
        task.mode !== normal && key === 'resume' ? normal : null;
      if (!next) return;
      task.mode = next;
      task.log.push(`A${current + 1} ${next}`);
    }
    task.focus = Math.min(task.step, 3);
  }

  function reviewControls() {
    if (state.role === 'pm_1') {
      return {
        '未提交': act('校验变更','validate','primary'),
        '已校验': act('提交变更申请','request','primary'),
        '已驳回': act('重新预览差异','revise','primary'),
        '构建失败': act('重新预览差异','revise','primary'),
        '基线变化': act('重新预览差异','revise','primary'),
        '已回退': act('重新预览差异','revise')
      }[kb.phase] || btn('切换审核人','roles');
    }
    return {
      '待审核': act('驳回','deny','danger') + act('同意变更','accept','primary'),
      '确认驳回': act('取消','cancel') + act('确认驳回','reject','danger'),
      '确认通过': act('取消','cancel') + act('批准并隔离构建','build','primary'),
      '隔离构建中': act('模拟失败','failure') + act('模拟回归通过','tested','primary'),
      '回归通过': act('模拟基线变化','stale') + act('核对基线并发布','release','primary'),
      '已发布': act('校验 K1 快照','verify'),
      '快照完整': act('取消','back') + act('授权回退至 K1','rollback','danger')
    }[kb.phase] || btn('切换申请人','roles');
  }
  function knowledge() {
    const preview = kb.preview === 'K2';
    const [name, version, place, quote] = docs[kb.doc];
    const relation = panel('产品依赖', `<div class="pad stack">
      <div class="row">${pick('K1 关系','k1',!preview)}${pick('K2 关系','k2',preview)}${btn('变更影响预览','go21','','quiet')}</div>
      <div class="op-map">
        <b>门禁读头</b><span>依赖</span><b>控制器</b><span class="${preview ? 'op-missing' : ''}">${preview ? '已移除' : '依赖'}</span><b>统一平台</b>
      </div>
      <p class="note${preview ? ' warn' : ''}">${preview ?
        'K2 无法推断读头是否依赖平台。已明确要求平台的项目仍保留该项。' :
        'K1 中读头通过控制器间接依赖统一平台。历史报价保留原有引用快照。'}</p>
    </div>`,badge('当前发布 ' + kb.release,'good'));
    const sources = panel('关联资料', `<div class="pad stack">
      <div class="row">${docs.map(([title,v], i) => pick(title+' '+v,'doc'+i,kb.doc === i)).join('')}</div>
      <h3>${name}</h3><p>${quote}</p>
      <p class="muted">${kb.preview} / t_demo 授权范围 / ${version} / ${place}</p>
    </div>`,badge('排除 D1@1'));
    const failure = ['已驳回','基线变化','构建失败'].includes(kb.phase);
    const info = failure ? 'K1 保持生效，请产品经理重新分析影响并提交。' :
      kb.phase === '已发布' ? '新任务使用 K2，历史引用不变。' :
      kb.phase === '快照完整' ? '已模拟核对 K1 快照，请确认回退。' :
      kb.phase === '回归通过' ? '回归结果符合预期，发布前须复核 K1 基线。' :
      state.role === 'pm_1' ? '申请人不能自行审批或发布。' : '仅独立审核人可发布或授权回退。';
    const review = panel('变更审核', `<div class="pad stack">
      ${details([['基线','K1'],['候选','K2'],['移除','控制器对统一平台的依赖'],['影响','读头对平台的间接依赖变为未知'],['申请人','pm_1'],['审核人','curator_1']])}
      <p class="${failure ? 'note bad' : 'muted'}">${info}</p>
      <div class="row op-controls">${reviewControls()}</div></div>`,badge(kb.phase, failure ? 'bad' : kb.phase === '已发布' ? 'good' : 'warn'));
    return split(`<div class="stack">${relation}${sources}</div>`,
      `<div class="stack">${review}${panel('变更记录', history(kb.log),badge('发布演练'))}</div>`);
  }
  const transitions = {
    validate: ['未提交','已校验'], request: ['已校验','待审核'],
    revise: [['已驳回','构建失败','基线变化','已回退'],'未提交'],
    deny: ['待审核','确认驳回'], accept: ['待审核','确认通过'],
    cancel: [['确认驳回','确认通过'],'待审核'], reject: ['确认驳回','已驳回'],
    build: ['确认通过','隔离构建中'], failure: ['隔离构建中','构建失败'],
    tested: ['隔离构建中','回归通过'], stale: ['回归通过','基线变化'],
    release: ['回归通过','已发布'], verify: ['已发布','快照完整'],
    back: ['快照完整','已发布'], rollback: ['快照完整','已回退']
  };
  function handleKnowledge(key) {
    if (key === 'k1' || key === 'k2') { kb.preview = key.toUpperCase(); return; }
    if (/^doc[01]$/.test(key)) { kb.doc = +key.slice(-1); return; }
    const requiredRole = ['validate','request','revise'].includes(key) ? 'pm_1' : 'curator_1';
    if (requiredRole !== state.role || !Object.hasOwn(transitions,key)) return;
    const [allowed,next] = transitions[key];
    if (![allowed].flat().includes(kb.phase)) return;
    if (key === 'release' && kb.release !== 'K1') return;
    kb.phase = next;
    kb.preview = key === 'rollback' ? 'K1' : 'K2';
    if (key === 'release' || key === 'rollback') kb.release = kb.preview;
    if (!['deny','accept','cancel','back'].includes(key)) kb.log.push(`${state.role} / ${next}`);
  }

  // D20 searches two fixture excerpts, never the full enterprise collection.
  function matching(term) {
    const normalize = value => value.toLowerCase().replace(/\s/g, '');
    return docs.map((doc, index) => ({doc,index}))
      .filter(({doc}) => doc.some(field => normalize(field).includes(normalize(term))));
  }
  function excerpt(index) {
    const [title, rev, position, quote] = docs[index];
    return `<h3>${title}</h3><p class="muted">${rev} / ${position}</p>
      <blockquote class="op-quote">${quote}</blockquote>
      ${details([['知识快照','K1'],['访问范围','t_demo / 本人商机'],['引用位置',index ? '平台授权、安装调试' : '控制器容量']])}`;
  }
  function evidenceSearch() {
    const stale = state.stale;
    const hits = stale ? [] : matching(lookup.term);
    const selector = `<div class="pad stack">
      <label for="op-keyword">资料名称、版本号或原文关键词</label>
      <div class="op-search"><input type="search" id="op-keyword" name="op-keyword" maxlength="80"
        autocomplete="off" placeholder="搜索已授权的项目资料" value="${esc(lookup.term)}">
        ${act('检索','find','primary')}</div>
      <div class="row">${pick('全部资料','all',lookup.term==='')}${pick('控制器','capacity',lookup.term==='控制器')}
        ${pick('统一管理','platform',lookup.term==='统一管理')}${act('无命中样例','absent','quiet')}</div></div>`;
    const rows = hits.map(({doc:[name,rev,position],index}) =>
      `<button type="button" class="listitem op-result" aria-pressed="${lookup.doc===index}" data-act="op-hit${index}">
        ${ico('book-open')}<span>${name}<small>${rev} / ${position}</small></span>
        ${lookup.doc===index ? badge('当前依据') : ico('chevron-right')}</button>`).join('');
    const empty = stale ? '授权依据需重新核验。恢复前不展示或引用原文。' :
      '当前范围没有命中，无法依据资料回答。请更换关键词，或请人工核实。';
    const search = panel('项目资料',selector,badge('K1 快照'));
    const results = panel('检索结果',rows || pad(note(empty,'warn') +
      `<div class="row">${stale ? btn('核验部署方案','go12') : act('清空检索条件','all')}</div>`),badge(hits.length+' 段'));
    const source = hits.length ? panel('原文定位',pad(excerpt(lookup.doc)+
      `<div class="row">${act('查看引用详情','source')}${btn('查看方案','go12','','quiet')}</div>`),badge('已授权','good')) :
      panel('原文定位',pad('<p class="muted">未引用任何段落。没有依据时不推断产品能力。</p>'),badge('暂不回答','warn'));
    return split(search + results, source);
  }
  function handleLookup(key) {
    const presets = {all:'',capacity:'控制器',platform:'统一管理',absent:'质保期限'};
    if (key === 'find' || Object.hasOwn(presets,key)) {
      lookup.term = key === 'find' ? document.getElementById('op-keyword').value.trim() : presets[key];
      lookup.doc = matching(lookup.term)[0]?.index ?? 0;
    } else if (!state.stale && /^hit[01]$/.test(key)) {
      const index = +key.at(-1);
      if (matching(lookup.term).some(row => row.index === index)) lookup.doc = index;
    }
  }
  // D21 is a differential view of the one approved rehearsal, not a graph editor.
  function impactPreview() {
    const before = panel('依赖关系对比', `<div class="pad stack">
      <h3>K1 原始关系</h3>
      <div class="op-map"><b>门禁读头</b><span>依赖</span><b>控制器</b><span>依赖</span><b>统一平台</b></div>
      <p class="muted">读头通过控制器间接依赖统一平台。</p>
      <h3>K2 撤销关系后</h3>
      <div class="op-map"><b>门禁读头</b><span>依赖</span><b>控制器</b><span class="op-missing">已撤销</span><b>统一平台</b></div>
      ${note('读头对平台的依赖变为未知。图谱不能据此认定无需平台。','warn')}</div>`,
      badge('当前发布 ' + kb.release,'good'));
    const use = panel('需求影响', pad(`<div class="row">
      ${pick('已明确要求平台','known',explicitPlatform)}${pick('未说明是否需要','unknown',!explicitPlatform)}</div>
      <p role="status">${explicitPlatform ? '保留统一平台。客户的明确需求仍然成立，无需重复询问。' :
        '暂不作结论。请核实各园区是否需要统一管理平台，再继续选型。'}</p>`),badge('脱敏示例'));
    const summary = panel('变更建议',pad(details([
      ['建议来源','A5 知识治理'],['基线','K1'],['变更类型','移除依赖'],['主体','CTRL'],['关系','dependsOn'],
      ['客体','PLATFORM'],['目的','验证撤边后旧推论是否失效']
    ]) + note('历史报价继续引用 K1。发布前需完成独立审核、隔离构建及回归。') +
      `<div class="row">${act(state.role === 'pm_1' ? '查看变更申请' : '进入独立审核','review','primary')}</div>`),badge(kb.phase));
    return split(before+use,summary);
  }
  function handleImpact(key) {
    if (key === 'known' || key === 'unknown') explicitPlatform = key === 'known';
  }

  // D22 simulates a separate, fixed replay. Only the display cursor changes.
  const sequence = [
    ['A1 商机识别','已保留客户消息并匹配本人商机。'],
    ['A2 需求分析','已核对三园区分布。'],
    ['A3 方案设计','读取 K1 授权资料。'],
    ['A3 方案设计','待销售核对选型，尚未交接报价。']
  ].map(([title, body], i) => ({seq:i+1,title,body}));
  const initialStream = () => ({ events: sequence.slice(0,2), mode: '在线', cursor: 2, duplicates: 0 });
  let stream = initialStream();
  function connection() {
    const done = stream.cursor === sequence.length;
    const offline = ['已断线','恢复失败'].includes(stream.mode);
    const controls = done ? act('模拟重复补发','duplicate') + act('重新演练','restartStream','primary') :
      offline ? (stream.mode === '已断线' ? act('模拟恢复失败','retryFail') : '') + act('从断点恢复','reconnect','primary') :
      act('模拟断线','disconnect','primary');
    const message = done ? (stream.duplicates ? '已忽略重复序号，未新增记录。' : '已按序补齐两条记录，未重跑任务。') :
      stream.mode === '恢复失败' ? '恢复失败。上次确认的序号仍为 2，可原位重试。' :
      offline ? '连接已中断，最后收到序号 2。尚未同步后续状态。' : '可在此模拟断线，观察后续记录如何按原顺序恢复。';
    const timeline = panel('记录时间线',`<ol class="op-events">${stream.events.map(({seq,title,body})=>
      `<li><span>${String(seq).padStart(2,'0')}</span><div><strong>${title}</strong><p class="muted">${body}</p></div>
       ${badge(seq>2 ? '补发' : '已接收',seq>2 ? 'good' : '')}</li>`).join('')}</ol>
       <div class="pad stack"><p role="status" class="note${offline ? ' warn' : ''}">${message}</p>
       <div class="row op-controls">${controls}</div></div>`, badge(stream.mode,offline ? 'warn' : 'good'));
    const status = panel('恢复检查',pad(details([
      ['最近序号',stream.cursor],['显示记录',stream.events.length+' 条'],['忽略重复',stream.duplicates+' 条'],
      ['恢复方式','按最近收到的事件序号续传']
    ]) + '<p class="muted">仅回放脱敏事件，不连接实时服务，不重复提交任何业务动作。</p>' +
      `<div class="row">${btn('返回协作回放','go10')}</div>`),badge('独立样例'));
    return split(timeline,status);
  }
  function handleStream(key) {
    if (key === 'disconnect' && stream.mode === '在线') stream.mode = '已断线';
    else if (key === 'restartStream') stream = initialStream();
    else if (key === 'retryFail' && stream.mode === '已断线') stream.mode = '恢复失败';
    else if ((key === 'reconnect' && ['已断线','恢复失败'].includes(stream.mode)) ||
             (key === 'duplicate' && stream.mode === '已恢复')) {
      const after = key === 'duplicate' ? 2 : stream.cursor;
      for (const event of sequence.filter(event => event.seq > after)) {
        if (event.seq <= stream.cursor) { stream.duplicates++; continue; }
        if (event.seq !== stream.cursor + 1) break;
        stream.events.push(event);
        stream.cursor = event.seq;
      }
      stream.mode = '已恢复';
    }
  }

  function timing(row) {
    const [id,, duration, input, output,, parts, summary] = row;
    let start = 0;
    const bars = parts.map((ms, i) => {
      const offset = start;
      start += ms;
      return `<div><div class="row between"><span>${['准备上下文','模型生成','工具调用','输出校验'][i]}</span>
        <span class="muted">${ms ? ms + ' ms' : '未执行'}</span></div>
        <div class="op-track"><span style="margin-inline-start:${100*offset/duration}%;width:${100*ms/duration}%"></span></div></div>`;
    }).join('');
    return panel('调用时间线', `<div class="pad stack">${bars}
      ${details([['输入',input+' Token'],['输出',output+' Token'],['耗时',(duration/1000).toFixed(2)+' s'],['示例费用',row[5] ? '¥ '+row[5] : '未知']])}
      <p class="note${row[5] ? '' : ' bad'}">${summary}</p></div>`,badge(id));
  }
  function comparison([id,name,expected,actual]) {
    return panel('回归详情',`<div class="pad stack">
      ${details([['项目',name],['预期',expected],['回放',actual]])}
      <p class="note${expected === actual ? '' : ' bad'}">${id === 'C09' ?
        'K2 撤销了控制器对平台的依赖。应从干净快照重建推理，不能复用 K1 的结论。' :
        '回放与预期一致，仅作界面演练。'}</p></div>`,badge(id));
  }
  function metrics() {
    readSample();
    const checking = monitor.tests;
    const rows = checking ? tests : runs;
    const headers = checking ? ['样例','测试项','预期','回放','结论'] : ['运行编号','任务','状态','耗时','Token','示例费用'];
    const table = rows.map((row, i) => {
      const failure = checking ? row[2] !== row[3] : row[5] === null;
      if (monitor.filtered && !failure) return '';
      const values = checking ? [row[2],row[3],failure ? badge('未通过','bad') : badge('通过','good')] :
        [failure ? badge('失败','bad') : badge('完成','good'),(row[2]/1000).toFixed(2)+' s',
          (row[3]+row[4]).toLocaleString('en-US'),failure ? '未知' : '¥ '+row[5]];
      return `<tr class="${i === monitor.index ? 'op-selected' : ''}"><td>${pick(row[0],'run'+i,i === monitor.index)}</td>
        <td>${row[1]}</td>${values.map(v => `<td>${v}</td>`).join('')}</tr>`;
    }).join('');
    const controls = `<div class="row">${pick('调用记录','traces',!checking)}${pick('评测集','tests',checking)}</div>`;
    const filter = act(monitor.filtered ? '显示全部' : checking ? '只看未通过' : '只看失败','filter');
    const list = panel(checking ? '回归样例' : '历史调用',`<div class="pad">${controls}</div>
      <div class="scroll"><table class="op-table ${checking ? 'op-tests' : 'op-traces'}"><thead><tr>${headers.map(h => `<th scope="col">${h}</th>`).join('')}</tr></thead>
      <tbody>${table}</tbody></table></div><p class="pad muted">脱敏样例回放。耗时与费用仅为示例，未调用模型或实际计费。</p>`, filter);
    return split(list,checking ? comparison(tests[monitor.index]) : timing(runs[monitor.index]));
  }
  function handleMonitor(key) {
    if (key === 'tests' || key === 'traces') {
      monitor.tests = key === 'tests';
      monitor.filtered = false;
      monitor.index = 0;
    } else if (key === 'filter') {
      monitor.filtered = !monitor.filtered;
      monitor.index = monitor.filtered ? (monitor.tests ? 3 : 2) : 0;
    } else if (/^run[0-4]$/.test(key)) monitor.index = +key.slice(-1);
    writeSample();
  }
  function allowed(id) {
    if (id === 'D14' || id === 'D21') return ['pm_1','curator_1'].includes(state.role);
    return ['D10','D15','D20','D22'].includes(id) && state.role === 'sales_1';
  }
  function render(id) {
    if (!allowed(id)) return panel('当前身份不可用',`<div class="pad">${btn('切换演示身份','roles')}</div>`);
    return ({D10:workflow, D14:knowledge, D15:metrics, D20:evidenceSearch, D21:impactPreview, D22:connection})[id]();
  }
  function click(action, el) {
    const key = action.slice(3);
    const id = /^(traces|tests|filter|run[0-4])$/.test(key) ? 'D15' :
      /^(all|find|capacity|platform|absent|hit[01]|source)$/.test(key) ? 'D20' :
      /^(known|unknown|review)$/.test(key) ? 'D21' :
      /^(disconnect|reconnect|duplicate|retryFail|restartStream)$/.test(key) ? 'D22' :
      /^(node[0-3]|pause|timeout|manual|resume|next|reset)$/.test(key) ? 'D10' : 'D14';
    if (!allowed(id)) return;
    if (key === 'source' && !state.stale && matching(lookup.term).some(row => row.index === lookup.doc)) {
      return popup('引用详情',excerpt(lookup.doc)+note('仅展示样例中可定位的段落，未加载整份文档。'));
    }
    if (key === 'review') { kb.preview = 'K2'; return go(14); }
    const keyboard = el?.matches?.(':focus-visible');
    ({D10:handleTask, D14:handleKnowledge, D15:handleMonitor, D20:handleLookup, D21:handleImpact, D22:handleStream})[id](key);
    draw();
    if (keyboard) {
      if (key === 'find') { document.getElementById('op-keyword')?.focus(); return; }
      const target = Array.from(document.querySelectorAll('button[data-act]')).find(b => b.dataset.act === action);
      (target || document.querySelector('.op-controls button'))?.focus();
    }
  }
  function seedKnowledge(stage) {
    Object.assign(kb,initialKb());
    state.role = 'pm_1';
    handleKnowledge('validate');
    handleKnowledge('request');
    state.role = 'curator_1';
    if (stage !== 'pending') {
      handleKnowledge('accept');
      handleKnowledge('build');
      if (stage === 'failed') handleKnowledge('failure');
      if (stage === 'published') { handleKnowledge('tested'); handleKnowledge('release'); }
    }
    return 14;
  }
  function scenarios() {
    return {
      D21(){state.role='pm_1'; return 21;},
      paused(){state.role='sales_1'; task=initial(); handleTask('pause'); return 10;},
      timeout(){state.role='sales_1'; task=initial(); handleTask('timeout'); return 10;},
      kbPending(){return seedKnowledge('pending');},
      kbFailed(){return seedKnowledge('failed');},
      kbPublished(){return seedKnowledge('published');},
      evalFailed(){state.role='sales_1'; failedFixture=true; return 15;},
      noEvidence(){state.role='sales_1'; handleLookup('absent'); return 20;},
      disconnected(){state.role='sales_1'; stream=initialStream(); handleStream('disconnect'); return 22;}
    };
  }
  return {render,click,scenarios};
})();
function operations(id) { return ops.render(id); }
function opAction(action, el) { ops.click(action, el); }
function opScenarios() { return ops.scenarios(); }
document.addEventListener('keydown', event => {
  if (event.key !== 'Enter' || event.isComposing || event.target.id !== 'op-keyword') return;
  event.preventDefault();
  opAction('op-find', event.target);
});
