'use strict';

// Offline A2 / A3 interaction study. The parser intentionally accepts only the park fixture.
(() => {
  const example = '三个园区共装 240 个读头，各园区 80 个，预算 36 万元含税。全新部署，需要统一平台和安装服务，申请打九二折。';
  const blank = example.replace('各园区 80 个，','');
  const papers = [
    ['D1@2', '门禁设备选型手册', '第 4 页第 2 段',
      '每台控制器最多接入 20 台读头。各园区独立配置，控制器数量分别向上取整后相加。仅有读头总数时须追问分布，不可假设平均分配。'],
    ['D2@1', '多园区部署说明', '第 2 页第 3 段',
      '统一管理项目按一套平台授权，安装调试按整个项目计一次。']
  ];
  const session = () => ({
    raw:example, extracted:example, reviewed:new Set(), stale:false,
    key:'', revision:1
  });
  let model = session();
  window.resetAnalysis = () => { model=session(); };
  window.loadAnalysis = text => {
    model.raw=String(text??'').slice(0,1200);
    model.extracted=model.raw;
  };
  const title = (text,actor,actions) => heading(text,
    `三园区门禁项目　 /　OP-001　 /　${actor} · 模拟`,actions);
  const pair = (a,b) => `<div class="ana-line">${a}${b}</div>`;
  const next = icon('arrow',16);
  const button = (act,label,cls='',symbol='',disabled=false) =>
    btn('ana-'+act,label,cls,symbol,disabled);
  const flag = (msg,error=false) =>
    `<span class="ana-flag ${error?'ana-alert':''}">${icon(error?'warn':'tick',16)}${msg}</span>`;

  function extract(raw) {
    const match = re => raw.match(re)?.[0] || '';
    const scope = match(/(?<![\d十百])(?:三|3)\s*个?园区/);
    const readers = match(/(?<![\d.])240\s*(?:个|台|只)?读头/);
    const equal = match(/(?:各|每个?)园区(?:均为|各装|均装|安装|装|为)?\s*80(?![\d.])\s*(?:个|台|只)?/);
    const separate = raw.match(/(?:分别(?:为|安装|装)?|园区分布|A、B、C)\s*[：:]?\s*([1-9]\d{0,2})\s*[/、,，]\s*([1-9]\d{0,2})\s*[/、,，]\s*([1-9]\d{0,2})(?!\d)/);
    const sites = separate ? separate.slice(1) : equal ? ['80','80','80'] : [];
    const distribution = separate?.[0] || equal;
    const amounts = match(/(?<![\d.])(?:36\s*万|360,?000)(?![\d.])\s*元?/);
    const tax = match(/含税/);
    const service = match(/统一(?:管理)?平台(?:和|、|及|与|及其|，)\s*安装(?:服务|调试)?/);
    const deploy = match(/全新部署|新装/);
    const discount = raw.match(/(?:申请)?(?:打)?(?:九二|9\.2)折|(?:折扣|优惠)(?:为)?\s*(\d{1,2}(?:\.\d{1,2})?)\s*%/);
    const rate = discount ? discount[1] || '8' : '';
    const fields = [
      ['园区范围','3 个园区',scope,'共有几个园区？'],
      ['读头总数','240 个',readers,'共需要多少个读头？'],
      ['园区分布',sites.join(' / ')+' 个',distribution,'A、B、C 园区各需几个读头？'],
      ['项目预算','¥ 360,000.00 含税',amounts && tax ? amounts+' · '+tax : '','含税预算是多少？'],
      ['部署范围','新装 · 统一平台与安装',deploy && service ? deploy+' · '+service : '','是新装吗？是否包括平台和安装？'],
      ['申请折扣',rate+'%',discount?.[0],'客户申请多少折扣？']
    ];
    const missing = fields.filter(row=>!row[2]);
    const conflict = /不含|不要|不需|无需|取消|不装|不安装|不打折|未税/.test(raw) || (equal&&separate) ||
      (distribution&&sites.reduce((n,v)=>n+Number(v),0)!==240);
    return {sites,rate,fields,missing,conflict,ok:!missing.length&&!conflict};
  }

  function analysisResults() {
    if(model.raw!==model.extracted) return `<div class="ana-empty">${icon('edit',23)}
      <b>原话有改动</b><p>请重新提取，原有商机尚未更新。</p></div>`;
    const x=extract(model.raw);
    const rows=x.fields.map(([name,value,source],i)=>
      `<tr><td>${name}</td><td>${source?'<b>'+esc(value)+'</b>':'<span class="ana-alert">待补充</span>'}</td>
        <td>${source?button('source:'+i,esc(source),'text','file'):'<span class="ana-flag ana-alert">原话未提供</span>'}</td></tr>`).join('');
    const warning=state.sent?'该版本已送审，需先创建修订。':x.conflict?'输入有冲突，请核实需求与数量。':
      x.missing.length?x.missing[0][3]:'请先核对客户原话与提取结果。';
    return `${pair('<h2>需求草稿</h2>',flag(x.missing.length?'待补充 '+x.missing.length+' 项':
      x.conflict?'待核实':'已提取 6 项',!x.ok))}
      <div class="ana-table"><table><thead><tr><th>字段</th><th>提取结果</th><th>原文依据</th></tr></thead>
      <tbody>${rows}</tbody></table></div>
      <div class="ana-footer"><span>${warning}</span><div class="actions">
      ${state.sent?go(3,'查看需求',''):x.missing.length?button('ask','查看追问','','note'):
      button('apply','确认并写入需求'+next,'primary','',!x.ok)}</div></div>`;
  }
  scenes[11] = () => `<div class="analysis-view">
    ${title('智能需求分析','A2 需求分析',button('sample',model.raw===blank?'载入完整样例':'模拟缺项','','reset'))}
    ${pair('<h2><label for="ana-raw">客户原话</label></h2>','<small>ACME　·　样例消息</small>')}
    <textarea id="ana-raw" rows="3" maxlength="1200" placeholder="粘贴三园区项目的需求原话">${esc(model.raw)}</textarea>
    <div class="ana-tools"><small>仅识别本项目样例措辞。点击依据可定位原文。</small>
      ${button('parse','重新提取','','note',!model.raw.trim())}</div>
    <div id="ana-result" aria-live="polite">${analysisResults()}</div>
  </div>`;

  document.addEventListener('input',event=>{
    if(event.target.id!=='ana-raw')return;
    model.raw=event.target.value;
    $('#ana-result').innerHTML=analysisResults();
    $('[data-act="ana-parse"]').disabled=!model.raw.trim();
  });
  function locate(row) {
    const text=extract(model.raw).fields[row][2].split(' · ');
    const area=$('#ana-raw');
    area.focus();
    area.setSelectionRange(Math.min(...text.map(t=>model.raw.indexOf(t))),
      Math.max(...text.map(t=>model.raw.indexOf(t)+t.length)));
  }
  function showQuestions() {
    const {missing}=extract(model.raw);
    pop('建议向客户确认',`<p>${missing.map(row=>row[3]).join('<br>')}</p>
      <small>仅预览，未向客户发送。收到答复后请补充原话并重新提取。</small>`,
      'ana-edit','返回补充');
  }
  function applyDraft() {
    const x=extract(model.raw);
    if(!x.ok || model.raw!==model.extracted || state.sent)return;
    Object.assign(state,{sites:x.sites,confirmed:true,missing:false,rate:x.rate,analysisRequest:model.raw});
    model.reviewed.clear();deskState.messages=[];
    move(3);
  }

  function paper(k) {
    const [id,name,loc,quote]=papers[k];
    pop(name,`<b>${id}　·　${loc}</b><p>${quote}</p><small>知识版本 K1 · 园区项目样例</small>`);
  }
  function proposalKey(){return [state.version,...state.sites].join('/');}
  function proposalDraft() {
    const quantities=state.sites.map(s=>Math.ceil(+s/20));
    const total=quantities.reduce((sum,x)=>sum+x,0);
    const dims=state.sites.map((count,i)=>
      `<tr><td>园区 ${'ABC'[i]}</td><td>${count} 个</td><td>${quantities[i]} 台</td>
        <td>${quantities[i]*20-(+count)} 个</td></tr>`).join('');
    const rows=[
      ['门禁读头','240 个','按确认需求配置',0],
      ['控制器',total+' 台',quantities.join(' + ')+' 台',0],
      ['统一管理平台','1 套','三个园区共用',1],
      ['安装调试','1 项','项目整体计一次',1]
    ].map(([name,qty,basis,k],i)=>{
      const done=model.reviewed.has(i);
      return `<tr><td><button type="button" class="ana-check" data-act="ana-check:${i}" aria-pressed="${done}" aria-label="核对${name}">
        <span>${done?icon('tick',14):''}</span>${name}</button></td><td>${qty}</td><td>${basis}</td>
        <td>${button('paper:'+k,papers[k][0],'text','file')}</td></tr>`;
    }).join('');
    return `<div class="ana-path">
      <strong>门禁读头</strong>${icon('arrow',16)}<strong>控制器</strong>${icon('arrow',16)}<strong>统一管理平台</strong>
      <small>产品依赖 · K1</small></div>
      ${pair('<h2>分区部署</h2>',button('paper:0','每台最多接入 20 个读头','text','book'))}
      <div class="ana-table"><table><thead><tr><th>位置</th><th>读头</th><th>控制器</th><th>可再接入</th></tr></thead><tbody>${dims}</tbody></table></div>
      ${pair('<h2>选型清单</h2>','<small>已核对 '+model.reviewed.size+' / 4 项</small>')}
      <div class="ana-table"><table><thead><tr><th>核对产品与服务</th><th>数量</th><th>配置说明</th><th>依据</th></tr></thead><tbody>${rows}</tbody></table></div>
      <div class="ana-footer"><span>${model.reviewed.size===4?'已核对全部行项。':'勾选名称前的方框，逐项核对。'}</span>
        <div class="actions">${button('stale','模拟来源失效','text')+button('quote','查看报价'+next,'primary','',model.reviewed.size!==4)}</div></div>`;
  }
  scenes[12] = () => {
    if(proposalKey()!==model.key){
      model.key=proposalKey();model.reviewed.clear();
    }
    const valid=ready()&&!model.stale;
    const barrier=!ready()?['需求尚未确认','请先补齐三个园区的读头数量，再生成方案。',go(3,'核对需求')]:
      ['引用来源已失效','D1@2 无法核实，已暂停本次选型。恢复依据后需重新核对所有行项。',button('restore','恢复样例来源','primary','book')];
    return `<div class="analysis-view">${title('智能方案生成','A3 方案设计',button('generate','重新生成','','reset',!valid))}
      ${valid?pair('<h2>门禁系统部署方案</h2>','<small>方案草稿 V'+model.revision+'　·　'+(model.reviewed.size===4?'行项已核对':'待人工确认')+'</small>')+proposalDraft():
        `<div class="ana-empty">${icon('warn',26)}<h2>${barrier[0]}</h2><p>${barrier[1]}</p>${barrier[2]}</div>`}
    </div>`;
  };
  window.analysisAction=(action,arg)=>{
    const n=Number(arg);
    switch(action){
      case 'ana-sample':
        window.loadAnalysis(model.raw===blank?example:blank);return redraw();
      case 'ana-parse':
        model.extracted=model.raw;redraw();return notify('已按样例规则提取，请核对原文。');
      case 'ana-source':return locate(n);
      case 'ana-ask':return showQuestions();
      case 'ana-edit':$('dialog').close();$('#ana-raw').focus();return;
      case 'ana-apply':
        if(state.sent||!extract(model.raw).ok||model.raw!==model.extracted)return;
        return pop('确认更新 OP-001？','<p>将用本次核对的园区数量和折扣更新演示需求。未送审的报价会重新计算。</p>','ana-confirm','确认更新');
      case 'ana-confirm':return applyDraft();
      case 'ana-paper':return paper(n);
      case 'ana-check':
        if(!ready()||model.stale)return;
        if(model.reviewed.has(n))model.reviewed.delete(n);
        else model.reviewed.add(n);
        return redraw();
      case 'ana-generate':
        if(ready()&&!model.stale)return pop('重新生成方案？','<p>使用已确认需求和 K1 生成新草稿，本次核对记录将清空。报价和审批不受影响。</p>','ana-regenerate','重新生成');
        return;
      case 'ana-regenerate':
        $('dialog').close();model.revision++;model.reviewed.clear();return redraw();
      case 'ana-stale':
      case 'ana-restore':
        model.stale=action==='ana-stale';model.reviewed.clear();return redraw();
      case 'ana-quote':
        if(ready()&&!model.stale&&model.key===proposalKey()&&model.reviewed.size===4)move(4);
    }
  };
})();
