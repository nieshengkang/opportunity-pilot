// Atlas knowledge governance and isolated playback. Only an explicit review can enter a build.
(() => {
  const state = () => live.db.kb;
  const stages = {
    draft:['D14','K1 生效'], invalid:['kbInvalid','需修正关系'], pending:['kbPending','待独立审核'],
    rejected:['kbRejected','已驳回'], build:['kbBuild','隔离构建中'], base:['kbBase','基线有变'],
    failed:['kbFailed','回归失败'], active:['kbPublished','K2 已发布'], rolled:['kbRolled','已回退至 K1']
  };
  const desc = '撤销控制器对统一管理平台的依赖。对缺失的依赖改为追问，保留客户明确提出的平台要求。';
  const ids = ['10','14','15','21','22'];
  const go = k => live.go(k);
  const warn = t => {live.msg(t); return false};
  const all = s => Array.from(document.querySelectorAll(s));
  const info = (title,body) => live.open(title,body,'知道了',()=>{});
  const details = () => stack(
    kv(['申请人','产品经理 · pm_1'],['候选','K1 → K2'],['直接依赖','移除控制器 → 平台'],['间接依赖','读头 → 平台变为未知']),
    slab(live.esc(state().desc || desc)),note('原有方案不变','历史引用仍可按 K1 核实。'));
  const style = 'font:inherit;color:#163764;background:#fff;border:1px solid #c5d6f3;border-radius:8px;padding:10px 12px;width:100%;line-height:1.65';
  const choice = (label,name,values) => '<label class="formitem">'+label+'<select id="'+name+'" style="'+style+'">'+
    values.map(([key,text])=>'<option value="'+key+'">'+text+'</option>').join('')+'</select></label>';
  const area = (label,name,value='') => '<label class="formitem">'+label+'<textarea id="'+name+'" rows="3" maxlength="120" style="'+style+';resize:vertical">'+live.esc(value)+'</textarea></label>';
  function seed(key){
    const item = Object.keys(stages).find(k=>stages[k][0]===key);
    const stage = item || ({D21:'draft',kbSelf:'pending',kbRollback:'active',kbRollbackFailed:'active'})[key];
    if(stage)Object.assign(state(),{stage,release:stage==='active'?'K2':'K1',desc,log:[],reason:'',blocked:key==='kbRollbackFailed'});
    if(['D10','takeover','timeout','paused'].includes(key))Object.assign(state(),{replay:key,finished:false,events:"D22"});
    if(['D22','disconnected','resumed','resync'].includes(key))state().events=key;
    if(['D15','evalEmpty','evalFailed'].includes(key))state().query=key==='evalEmpty'?'R-0000':'';
  }
  function home(user){
    const k=state();
    if(user==='S')return k.replay||'D10';
    if(user==='X')return 'D15';
    if(user==='P')return k.stage==='rejected'?'kbRejected':k.stage==='invalid'?'kbInvalid':'D14';
    return (stages[k.stage]||stages.draft)[0];
  }
  function move(next,entry){
    const k=state();
    k.stage=next;
    k.release=next==='active'?'K2':'K1';
    (k.log ||= []).push(stages[next][1]);
    live.projects?.().forEach(project=>{project.kb=k});
    live.save();
    go(entry||stages[next][0]);
  }
  function record(){
    const k=state();
    const entries=(k.log||[]).slice(-6);
    live.open('知识发布记录',stack(
      kv(['当前发布',k.release],['变更进展',stages[k.stage][1]]),
      entries.length?slab(entries.map((s,i)=>(i+1)+'　'+s).join('<br>')):note('本次演练','当前状态以本页记录为准。'),
      note('保留历史依据','既有方案仍引用其生成时的知识快照。','gray')),
      k.stage==='draft'?'查看知识库':'查看当前进展',()=>go(home('K')));
  }
  function edit(){
    const k=state();
    if(role!=='P'||!['draft','invalid','rejected','failed','base','rolled'].includes(k.stage))return warn('当前申请已冻结，请查看变更进展。');
    live.open('编辑 K2 变更',stack(
      choice('移除直接依赖','kbEdge',[['ok','控制器 → 统一管理平台'],['bad','控制器 → 门禁读头']]),
      area('影响说明','kbImpact',$('#kbReply')?.value||k.desc||desc),
      note('先校验关系方向','保存并预览不会修改当前生效的 K1。')),'校验并预览',()=>{
      const s=$('#kbImpact').value.trim();
      if(!s)return warn('请填写变更的影响说明。');
      k.desc=s;
      if($('#kbEdge').value==='bad')move('invalid');
      else move('draft','D21');
    });
  }
  function verifyBuild(){
    if(role!=='K'||state().stage!=='build')return warn('需要独立审核通过后才能进入构建。');
    live.open('隔离构建与发布检查',stack(kv(['候选','K2'],['当前发布',state().release],['审核人','知识管理员 · curator_1']),
      choice('模拟检查结果','kbResult',[['ok','回归通过，发布基线一致'],['failed','C09 回归失败，推断未清理'],['base','发布基线已变更']]),
      note('发布前复核','回归通过且基线一致才会切换到 K2。')),'执行检查',()=>{
      if(state().release!=='K1'||state().stage!=='build'||role!=='K')return warn('审核状态已改变，请刷新任务。');
      const result=$('#kbResult').value;
      move(result==='ok'?'active':result);
    });
  }
  function paintKnowledge(){
    const k=state();
    if(k.release==='K2'&&k.stage==='draft')k.stage='active';
    const expected=({kbSelf:'pending',kbRollback:'active',kbRollbackFailed:'active'})[id]||Object.keys(stages).find(s=>stages[s][0]===id);
    if(id!=='D14'&&expected&&k.stage!==expected){
      document.querySelectorAll('body>.scrim').forEach(el=>el.remove());
      $('#workspace').innerHTML=hero('知识变更记录','企业知识库',k.release+' 生效')+
        '<div class="paper">'+box('申请进展','history',empty('pause','这条记录已更新','当前进展为「'+stages[k.stage][1]+'」，旧页面不能再次提交。','查看变更进展','返回知识库'))+'</div>';
      return;
    }
    if(id==='D14'){
      const right=$('#workspace .paper .box:last-child');
      const status=right.querySelector('.badge');
      if(status)status.textContent=stages[k.stage][1];
      if(k.stage!=='draft'){
        const cta=$('#workspace .hero .primary');
        cta.textContent=({pending:'切换至独立审核',active:'查看生效版本',rolled:'预览变更影响',invalid:'修正关系',rejected:'查看驳回原因'})[k.stage]||'查看变更进展';
      }
      if(k.release==='K2'){
        $('#workspace .hero .badge').textContent='K2 生效';
        const graph=$('#workspace .diagram');
        graph.querySelector('.badge').textContent='间接关系未知';
        graph.querySelector('.minor:last-child').textContent='K2 仅保留读头对控制器的直接依赖';
        graph.querySelectorAll('path[marker-end]')[1]?.remove();
        graph.querySelector('path[stroke-dasharray]')?.setAttribute('stroke','#a7b7ce');
        all('#workspace .diagram .blue').at(-1).textContent='已移除';
        right.querySelector('.stack').innerHTML=metrics(['版本','K2','当前生效'],['直接关系','1<em>条</em>','仅保留读头到控制器'])+
          kv(['领域','门禁设备'],['容量规则','20 个读头 / 台'],['访问范围','本租户已授权成员'])+
          note('平台依赖未知','保留已确认的明确要求。未确认的情况需要追问。');
        right.querySelector('.bottom').innerHTML=note('旧版可查','此前已生成的方案仍引用 K1。','gray');
      }
    }
    if(id==='D21'){
      const area=$('#workspace .box:last-child .slab');
      area.textContent=k.desc||desc;
      area.style.cssText='max-height:130px;overflow:auto;overflow-wrap:anywhere';
      if(k.stage!=='draft'){
        $('#workspace .box:last-child button.primary').textContent=k.stage==='pending'?'切换至独立审核':'查看变更进展';
        $('#workspace .hero .badge').textContent=stages[k.stage][1];
        $('#workspace .box:last-child .footer .minor').textContent='当前发布 '+k.release+' · 只读预览';
        $('#workspace .box:last-child .panel-title h2').textContent='变更记录';
        all('#workspace .hero button').at(-1).remove();
        if(k.stage==='pending')$('#workspace .hero button').insertAdjacentHTML('beforebegin',btn('尝试自审')+'　');
        if(k.stage==='active')all('#workspace .box:last-child .info-line .badge')[0].textContent='K2';
      }
    }
    if(id==='kbPending'){
      $('#workspace .paper .box .notice p').textContent=k.desc||desc;
      $('#workspace .paper .box .notice p').style.cssText='max-height:52px;overflow:auto;overflow-wrap:anywhere';
    }
    if(id==='kbRejected'){
      if(k.reason){
        const reason=$('#workspace .paper .box .notice p');
        reason.textContent=k.reason;
        reason.style.cssText='max-height:48px;overflow:auto;overflow-wrap:anywhere';
      }
      $('#workspace .textbox').outerHTML=area('补充内容','kbReply',k.desc||desc).replace('补充内容','');
    }
    if(id==='kbBuild'){
      $('#workspace .footer button.primary').classList.remove('primary');
      $('#workspace .footer .action').insertAdjacentHTML('beforeend',btn('继续检查','primary'));
    }
    if(id==='kbRollback')$('.scrim .dialog .footer').insertAdjacentHTML('beforebegin',
      choice('模拟快照校验','kbCheck',[['ok','授权和快照校验通过'],['bad','历史快照校验失败']]));
  }
  function action(t,el){
    const k=state();
    const current=()=>go(home('K'));
    switch(t){
      case '知识管理':case '企业知识库':case '查看当前知识库':case '返回知识库':go('D14');break;
      case '发布记录':case '版本记录':case '查看历史':case '查看版本记录':record();break;
      case '查看变更进展':case '查看驳回原因':case '查看生效版本':current();break;
      case '变更影响':case '预览变更影响':
        if(k.stage==='rolled')move('draft','D21');
        else if(k.stage==='draft'&&role==='P')go('D21');
        else info('变更影响预览',details());break;
      case '查看影响预览':case '查看申请':info('变更影响预览',details());break;
      case '查看关系定义':info('关系定义',stack(slab('依赖关系可沿同方向传递，例如读头 → 控制器 → 平台。'),
        note('缺少关系不等于无需平台','移除第二条直接关系后，第一条仍成立。旧的间接推断失效，需核对明确需求。')));break;
      case '查看原文':{
        const doc=q.knowledge.documents[el.closest('.horizontal')?.textContent.includes('D2@1')?1:0];
        info(doc.title,stack(row(badge(doc.id),badge(k.release,'green'),sub('第 '+doc.page+' 页 · 第 '+doc.paragraph+' 段')),slab(doc.text),note('访问范围','仅限本租户已授权成员。')));break;
      }
      case '保留草稿':live.save();go('D14');break;
      case '重新编辑':case '修正关系':case '补充说明':edit();break;
      case '提交审核':
        if(role!=='P'||k.stage!=='draft'){warn('当前状态无法再次提交。');break}
        live.open('提交 K2 变更',details(),'提交并切换至知识管理员',()=>{if(role!=='P'||k.stage!=='draft')return warn('变更已提交。');move('pending')});break;
      case '切换至独立审核':current();break;
      case '尝试自审':if(k.stage==='pending'&&role==='P')go('kbSelf');else current();break;
      case '驳回':
        if(role!=='K'||k.stage!=='pending'){warn('当前没有待处理的独立审核。');break}
        live.open('驳回并退回申请人',area('驳回原因','kbWhy'),'确认驳回',()=>{
          const s=$('#kbWhy').value.trim();
          if(!s)return warn('请说明驳回原因。');
          if(role!=='K'||k.stage!=='pending')return warn('审核任务已关闭。');
          k.reason=s;move('rejected');
        });break;
      case '同意并构建':
        if(role!=='K'||k.stage!=='pending'){warn('需要知识管理员处理待审任务。');break}
        move('build');break;
      case '继续检查':case '查看构建记录':verifyBuild();break;
      case '重新分析':
        if(k.stage==='base'||k.stage==='failed')move('draft','D21');else current();
        break;
      case '查看失败项':go('evalFailed');break;
      case '核对回退条件':
        if(role==='K'&&k.stage==='active'&&k.release==='K2')go('kbRollback');else warn('需要管理员核对当前发布版本。');
        break;
      case '确认回退':
        if(id!=='kbRollback'||role!=='K'||k.release!=='K2'||k.stage!=='active'){warn('当前不能执行回退。');break}
        if($('#kbCheck')?.value!=='ok'){k.blocked=true;go('kbRollbackFailed');break}
        k.blocked=false;move('rolled');break;
      case '查看验证记录':
        live.open('历史快照未通过校验',stack(kv(['当前版本','K2'],['目标版本','K1'],['检查结果','未能确认快照完整性']),
          note('已停止回退','请确认历史快照可用后重新核验。','amber')),'重新核验',()=>go('kbRollback'));break;
      case '保留 K2':case '返回申请':case '关闭':
        if(id==='kbSelf')go('D21');else if(id==='kbRollback')current();else return false;break;
      default:return false;
    }
    return true;
  }

  function playback(t){
    const k=state();
    switch(t){
      case '协作回放':case '返回回放':case '查看协作回放':go(k.replay||'D10');break;
      case '查看记录':case '全部记录':case '查看协作记录':case '协作记录':go(k.events||'D22');break;
      case '回到项目':go('D02');break;
      case '返回智能工作台':go('D09');break;
      case '暂停回放':case '保持暂停':go('paused');break;
      case '人工接管':go('takeover');break;
      case '重试当前步骤':case '继续回放':go('D10');break;
      case '核对后交还':case '核对选型':
        live.open('核对本次回放选型',stack(kv(['容量依据','K1 · D1@2 · 每台 20 个读头'],['选型','3 个园区 × 4 台控制器'],['平台与安装','统一平台 1 套，安装 1 项']),
          choice('模拟资料核验','kbLookup',[['ok','授权资料有效'],['late','检索超时']]),note('仅回放样例','不保存报价、不送审。')),'确认选型',()=>{
            if($('#kbLookup').value!=='ok')return go('timeout');
            k.finished=true;go('D10');
          });break;
      case '重新回放':k.finished=false;go('D10');break;
      case '查看试算结果':info('回放完成 · A4 试算',stack(kv(['试算依据','固定样例 · K1 · PL-01'],['折扣','8%'],['含税金额','¥ 353,464.00'],['预算结余','¥ 6,536.00']),note('仅供演练','没有修改商机、生成正式报价或发起审批。')));break;
      case '查看最新事件':
        if(id==='resumed')info('最后确认事件',stack(kv(['事件序号','04'],['交接内容','等待销售复核选型']),note('重复事件未执行','已读取到序号 04，没有更晚的记录。')));
        else go('resumed');
        break;
      case '模拟断线':go('disconnected');break;
      case '从断点继续':go('resumed');break;
      case '模拟序号缺失':go('resync');break;
      case '重新拉取快照':go('resumed');break;
      default:return false;
    }
    return true;
  }
  function paintReplay(){
    const k=state();
    $('#workspace .hero .idrow').innerHTML='三园区门禁项目<i></i>固定回放样例<i></i>合成演示';
    if(pn==='10'){
      k.replay=id;
      $('#workspace .trace-row .minor').textContent='已关联回放样例 OP-001';
      if(id==='D10'&&k.finished){
        $('#workspace .paper .steps').outerHTML=steps(['商机识别','需求分析','方案设计','报价试算'],4);
        $('#workspace .hero .badge').textContent='已完成';
        $('#workspace .paper .notice').outerHTML=note('试算完成 · ¥ 353,464.00','按固定样例折扣 8% 试算，未生成正式报价。','green');
        $('#workspace .footer .action').innerHTML=btn('重新回放')+btn('查看试算结果','primary');
        $('#workspace .trace').innerHTML=trace(['ok','A1　商机识别','已关联样例'],['ok','A2　需求分析','分园区数量已确认'],['ok','A3　方案设计','选型已核对'],['ok','A4　报价试算','已完成，未发起审批']);
        $('#workspace .paper .box .stack .row .row:last-child .minor').textContent='已核对';
      }
    }else{
      k.events=id;
      if(id==='disconnected'||id==='D22'||id==='resumed')$('#workspace .hero button').insertAdjacentHTML('beforebegin',btn(id==='disconnected'?'模拟序号缺失':'模拟断线')+'　');
    }
    live.save();
  }
  function evaluation(t){
    const k=state();
    switch(t){
      case '演练记录':case '运行与评测':case '调用记录':case '清除筛选':case '清空':k.query='';go('D15');break;
      case '回归评测':go('evalFailed');break;
      case '筛选':
        k.query=$('#runQuery').value.trim().toUpperCase();
        go(!k.query||/^R-104[4-8]$/.test(k.query)?'D15':'evalEmpty');break;
      case '查看差异':
        live.open('C09 · 撤边推理差异',stack(
          sheet(['检查项','预期','历史回放'],[['读头 → 控制器','依赖','依赖'],['控制器 → 平台','已移除','已移除'],['读头 → 平台','未知',badge('仍推断依赖','red')]]),
          note('检查缓存与推理索引','历史回放仅用于定位问题，不能作为正式发布依据。','amber')),
          k.stage==='failed'?'重新预览并送审':'返回评测',()=>{if(k.stage==='failed')move('draft','D21')});break;
      default:return false;
    }
    return true;
  }
  function paintEvaluation(){
    const k=state();
    if(id!=='evalFailed'){
      const filter='<input aria-label="运行编号" maxlength="20" id="runQuery" placeholder="运行编号，如 R-1046" value="'+live.esc(k.query||'')+'" style="'+style+';width:230px">';
      if(id==='evalEmpty')$('#workspace .control').outerHTML=filter;
      else {
        const header=$('#workspace .hero button');
        header.parentElement.style.cssText='display:flex;align-items:center;gap:12px';
        header.insertAdjacentHTML('beforebegin',filter+btn('筛选','primary'));
      }
      $('#runQuery').addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();e.stopPropagation();evaluation('筛选')}});
    }
    if(id==='evalEmpty')return;
    const failed=id==='evalFailed';
    const rows=all('#workspace .sheet tbody tr');
    const details=$('#workspace .paper .box:last-child');
    const first=details.innerHTML;
    function select(tr){
      rows.forEach(row=>row.classList.toggle('selected',row===tr));
      const cols=[...tr.cells].map(td=>live.esc(td.textContent.trim()));
      if(cols[0]===(failed?'C09':'R-1046')){details.innerHTML=first;return}
      details.innerHTML='<div class="spread panel-title"><h2>'+cols[0]+' · '+cols[1]+'</h2>'+badge(cols.at(-1),'green')+'</div>'+
        stack(note(failed?'样例通过':'调用完成',failed?'当前单项符合预期。整体回归结果还需核对其他样例。':'仅展示脱敏记录，未触发实际模型调用。','green'),
          failed?kv(['预期',cols[2]],['实际回放',cols[3]]):kv(['耗时',cols[2]],['Token',cols[3]],['示例费用',cols[4]]))+
          '<div class="bottom">'+sub('脱敏样例 · 离线回放')+'</div>';
    }
    for(const tr of rows){
      tr.tabIndex=0;
      tr.style.cursor='pointer';
      tr.setAttribute('aria-label','查看 '+tr.cells[0].textContent+' 明细');
      tr.onclick=e=>{e.stopPropagation();select(tr)};
      tr.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();e.stopPropagation();select(tr)}};
      if(!failed&&k.query){
        tr.hidden=tr.cells[0].textContent!==k.query;
        if(!tr.hidden){
          select(tr);
          const timeout=k.query==='R-1046';
          $('#workspace .hero .badge').outerHTML=badge(timeout?'检索超时':'完成',timeout?'red':'green');
          $('#workspace .nums').outerHTML=metrics(['筛选结果','1<em>次</em>'],['正常完成',Number(!timeout)+'<em>次</em>'],['检索超时',Number(timeout)+'<em>次</em>']);
        }
      }
    }
  }
  function paint(){
    if(!ids.includes(pn))return;
    if(pn==='14'||pn==='21')paintKnowledge();
    else if(pn==='15')paintEvaluation();
    else paintReplay();
  }
  function click(t,el){
    if(['企业知识库','知识管理','变更影响','发布记录','版本记录'].includes(t)||pn==='14'||pn==='21')return action(t,el);
    if(['协作回放','协作记录'].includes(t)||pn==='10'||pn==='22')return playback(t);
    if(['运行与评测','演练记录'].includes(t)||pn==='15')return evaluation(t);
    return false;
  }
  window.liveKnowledge={seed,home,paint,click};
})();
