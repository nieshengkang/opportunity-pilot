'use strict';
const modal=$('dialog');
let timer;
function notify(msg) {
  const node=$('#notice');
  node.textContent=msg;
  node.classList.add('show');
  clearTimeout(timer);
  timer=setTimeout(()=>node.classList.remove('show'),3200);
}
function pop(title,content,action='',yes='确认') {
  modal.innerHTML=`<div class="panel-head"><h2 id="dialogTitle">${title}</h2>${tool('close','关闭','close')}</div>
  <div class="pad stack">${content}</div><div class="footer">${btn('close',action?'取消':'知道了')+ (action?btn(action,yes,'primary'):'')}</div>`;
  if(!modal.open)modal.showModal();
  (modal.querySelector('textarea')||modal.querySelector('.footer button')).focus();
}
function move(n) {
  if(modal.open)modal.close();
  document.body.classList.remove('nav-open');
  if(n!==route()) location.hash=id(n);
  else { if(page!==n){sideTab='chat';if(compact.matches)panelOpen=false;} page=n;render();window.scrollTo(0,0); }
}
window.addEventListener('hashchange',()=>move(route()));
function redraw() {
  const act=document.activeElement?.dataset.act;
  render();
  const replacement=act && Array.from(document.querySelectorAll('#app [data-act]')).find(el=>el.dataset.act===act);
  if(replacement)replacement.focus({preventScroll:true});
}
function draft() {
  if(state.sent)state.version++;
  Object.assign(state,{sent:false,reviews:[false,false],rejected:'',actor:0,packed:false,revoked:false});
}
function newExample(n) {
  state=fresh(n);deskState=resetDesk();sideTab="chat";window.resetAnalysis();window.resetOps();move(n);
}
function transition(action,arg) {
  const n=Number(arg);
  const p=price(), a=state.actor, r=state.role;
  if(action.startsWith('ops-'))return window.opsAction(action,arg);
  if(action.startsWith('ana-'))return window.analysisAction(action,arg);
  switch(action) {
    case 'go': return move(n);
    case 'close': return modal.close();
    case 'menu': return document.body.classList.toggle('nav-open');
    case 'theme': return document.body.classList.toggle('dark');
    case 'about': return pop('商机智航 · 交互原型',`<p>十五个设计场景共用一组虚构的园区门禁数据。左侧导航保留当前演练状态。刷新页面或重置场景即可重新开始。</p>
      <p>如需单独演示审批和交付，可载入对应样例。切换样例会清空本次演练。</p>
      <div class="actions">${btn('example:6','双人待审样例')+btn('example:7','双审通过样例')}</div>${hint('角色切换只用于设计评审。不会请求接口、签发身份、生成真实文件或更新研发台账。')}\n`);
    case 'loadDemo': return pop('载入独立样例？','<p>将清空当前演练，载入场景预设的审批状态。</p>','example:'+n,'载入样例');
    case 'example': return newExample(n);
    case 'reset': return pop('重置当前演练？','<p>将清空本次编辑、会签结果和走查记录，恢复当前页面的初始样例。</p>','example:'+page,'重置演练');
    case 'role': state.role=n; return redraw();
    case 'outside': state.role=5; return move(1);
    case 'inspect': return pop('模拟访问 · '+people[r][2],
      r===0?hint('200　仅可查看本人商机 OP-001。','teal','tick'):
      hint('404　对象不可见。'+(r===5?'当前租户无可见记录。':r<3?'当前未分派关联任务。':'当前岗位无权读取商机。'),'amber','lock'));
    case 'stage': state.stage=n; return redraw();
    case 'proposal':if(ready())move(12);return;
    case 'missing':
      if(state.sent)return;
      deskState.messages=[];state.analysisRequest='';state.missing=!state.missing;
      state.sites=state.missing?['','','']:['80','80','80'];
      state.confirmed=false; redraw();$('#site0').focus(); return;
    case 'confirm':
      if(!requirementsOK()||state.sent)return;
      state.confirmed=true; return move(4);
    case 'sources':
      return pop('选型依据 · K1',`<div><b>门禁设备选型手册</b><small>D1@2 · 第 4 页第 2 段</small></div>
        <p>每台控制器最多接入 20 台读头。各园区独立配置，控制器数量分别向上取整后相加。仅有读头总数时须追问各园区数量，不可假设平均分配。</p>
        <div><b>多园区部署说明</b><small>D2@1 · 第 2 页第 3 段</small></div><p>统一管理项目按一套平台授权，安装调试按整个项目计一次。</p>`);
    case 'rate':
      if(!state.sent){state.rate=arg;deskState.messages=[];redraw();}
      return;
    case 'submit':
      if(!ready()||p.reason||state.sent)return;
      return pop('提交报价 V'+state.version+'？',line('含税报价',yuan(p.total))+line('会签岗位',p.dual?'技术、财务':'技术')+
        hint('本版本提交后只读，后续变更需创建修订。'),'send','确认送审');
    case 'send':
      if(!ready()||p.reason||state.sent)return;
      state.sent=true;state.actor=0;return move(6);
    case 'revise':
      return pop('创建新修订？','<p>将复制当前选型和折扣。当前审批不再适用，修订后需要重新提交。</p>','doRevise','创建草稿');
    case 'doRevise':
      draft();return move(4);
    case 'stale': return pop('旧版回调已忽略',hint('V1 与当前 V2 不一致。V2 的两项审批仍待处理，未生成交付包。','amber','clock'));
    case 'restore':
      return pop('以 V1 创建修订？','<p>载入 C06 的旧版内容，使用 8% 折扣创建 V3 草稿。不会写回 V1 或复用旧决定。当前演练将重置。</p>','doRestore','创建 V3 草稿');
    case 'doRestore':
      state=fresh(4);state.version=3;deskState=resetDesk();window.resetAnalysis();move(4);return notify('已载入 V3 草稿，请重新核价送审。');
    case 'aboutApproval':
      return pop('审批规则 · 样例',hint('技术必审。折扣超过 5% 加财务审批，超过 10% 或超预算禁止送审。')+
        '<p>申请人不能自审。每个岗位只能提交一次决定，任一有效驳回终止本轮。修订后必须重新审批。</p>');
    case 'actor':
      if(!state.rejected&&state.sent&&(n===0||p.dual)){state.actor=n;redraw();}
      return;
    case 'reject':
    case 'approve':
      if(!state.sent||state.reviews[a]||state.rejected)return;
      if(action==='reject')return pop('驳回本轮报价',`<label>驳回理由<textarea id="reason" rows="3" maxlength="100" required placeholder="请输入需要修订的内容"></textarea></label><small id="error" role="alert">必填，最多 100 字。驳回后本轮关闭。</small>`,'deny','确认驳回');
      return pop('确认同意'+(a?'财务':'技术')+'审核？',line('当前受派人',people[a+1][0])+line('报价版本','V'+state.version)+line('含税金额',yuan(p.total))+hint('该决定提交后，本岗位不能重复决定。'),'agree','确认同意');
    case 'agree':
    case 'deny':
      if(!state.sent||state.reviews[a]||state.rejected)return;
      if(action==='deny'){
        const reason=$('#reason').value.trim();
        if(!reason){$('#error').textContent='请填写驳回理由。';$('#reason').focus();return;}
        state.rejected=reason;
      } else state.reviews[a]=true;
      modal.close();return redraw();
    case 'revoke': state.revoked=!state.revoked;return redraw();
    case 'preview': {
      if(!approved()||state.revoked)return;
      const detail=[line('报价版本','V'+state.version)+line('含税金额',yuan(p.total)),
        line('读头 / 控制器','240 个 / '+p.rows[1].qty+' 台')+line('部署配置','平台、安装各一项'),
        line('D1@2','第 4 页第 2 段')+line('D2@1','第 2 页第 3 段'),
        documents.map(d=>line(d[2],d[1])).join('')];
      return pop(documents[n][2]+' · 内容预览',detail[n]+hint('仅展示样例内容，不创建文件。'));
    }
    case 'pack':
      if(!approved()||state.packed||state.revoked)return;
      return pop('申请交付包？',line('申请人','林知远 · 销售')+line('批准金额',yuan(p.total))+hint('当前版本只生成一份样例包，不会对外发送。'),'generate','确认申请');
    case 'generate':
      if(!approved()||state.revoked||state.packed)return;
      state.packed=true;modal.close();redraw();return notify('已生成 1 份样例包');
    case 'take':
      if(!approved()||!state.packed||state.revoked)return;
      return pop('模拟下载 · V'+state.version,hint('已核对样例权限和批准版本。未下载实际文件。','teal','tick')+line('交付包','OP-001-V'+state.version)+line('文件数量','4'));
    case 'check':
      state.checked=state.checked.includes(n)?state.checked.filter(v=>v!==n):state.checked.concat(n);
      return redraw();
    case 'filter': state.filter=arg;return redraw();
    case 'visit':
      if(n===9)return pop('知识发布 · E10','<p>产品经理申请删除控制器到平台的依赖边，知识管理员独立审核。K2 中依赖关系未知，客户明确要求的平台仍保留。</p>'+hint('此处仅推演职责，未发布知识版本。')+btn('go:14','知识库预览','text','book'),'roles','查看岗位权限');
      return move(targets[n]);
    case 'roles': state.role=3;return move(1);
    default:return deskAction(action,arg);
  }
}
document.addEventListener('click',e=>{
  const b=e.target.closest('[data-act]');
  if(!b||b.disabled)return;
  e.preventDefault();
  transition(...b.dataset.act.split(':'));
});
document.addEventListener('keydown',e=>{if(e.key==='Escape')document.body.classList.remove('nav-open');});
document.addEventListener('input',e=>{
  if(state.sent)return;
  const el=e.target;
  if(/^site[0-2]$/.test(el.id)){
    state.sites[Number(el.id.at(-1))]=el.value;
    el.setAttribute('aria-invalid',String(!/^[1-9]\d{0,2}$/.test(el.value)));
    state.confirmed=false;
    deskState.messages=[];
    $('[data-act="proposal"]').disabled=true;
    $('#demandHint').innerHTML=demandHint();
    $('[data-act="confirm"]').disabled=!requirementsOK();
  }else if(el.id==='rate'){
    state.rate=el.value;deskState.messages=[];
    updateAssistant();
    $('#priceBody').innerHTML=pricingBody();
  }
});
render();
