function knowledge(){
  // Independent simulated scenes. Only the sales replay uses the selected opportunity.
  const bottom=x=>`<div class="bottom">${x}</div>`
  const band=(text,end)=>`<div class="spread"><h3>${text}</h3>${end}</div>`
  const idLine=(...xs)=>xs.join('<i></i>')
  const bar=(pct,color='#407fff')=>`<div style="height:9px;background:#e8f0fb;overflow:hidden;border-radius:6px;margin-top:11px"><div style="width:${pct}%;height:100%;background:${color};border-radius:6px"></div></div>`
  const routes=(...nodes)=>`<div class="row" style="gap:8px;justify-content:space-between">${nodes.map(([ic,title,detail,i])=>`<div class="row" style="background:white;border:1px solid #dfebfb;border-radius:12px;padding:16px 12px;width:213px">${square(ic,i)}${block(title,detail)}</div>`).join(I('arrow-right',22))}</div>`
  // Show the two direct edges and their transitive interpretation separately.
  function graph(k2=false){
    const node=(x,p,t,s)=>`<div class="node" style="width:186px;left:${x}%;top:91px;padding:14px;height:90px;gap:11px;transform:translateX(-50%)"><div class="square"><img src="${products[p]}"></div>${block(t,s)}</div>`
    return `<div class="diagram" style="height:250px">
      <svg viewBox="0 0 766 250" preserveAspectRatio="none">
       <defs><marker id="k-arrow" markerWidth="7" markerHeight="7" refX="5" refY="3" orient="auto"><path d="M0 0L6 3L0 6" fill="#468cff"/></marker></defs>
       <g fill="none" stroke="#468cff" stroke-width="2.4">
       <path d="M210 137H286" marker-end="url(#k-arrow)"/>
       ${k2?'<path d="M475 137H554" stroke="#e18954" stroke-dasharray="6 6"/><circle cx="515" cy="137" r="11" fill="#fff" stroke="#f19e57"/><path d="M510 132L520 142M520 132L510 142" stroke="#da7727"/>':'<path d="M475 137H554" marker-end="url(#k-arrow)"/>'}
       <path d="M115 90V65Q115 45 135 45H630Q650 45 650 65V88" stroke="${k2?'#a7b7ce':'#8a7de9'}" stroke-dasharray="6 5"/></g>
      </svg>
      <div class="center" style="position:absolute;top:29px;left:0;right:0">${badge(k2?'间接关系未知':'可推断间接依赖',k2?'amber':'')}</div>
      ${node(15,'reader','门禁读头','READER')}${node(50,'board','控制器','CTRL')}${node(85,'platform','统一管理平台','PLATFORM')}
      <div class="center blue" style="position:absolute;top:105px;left:32%;transform:translateX(-50%);font-size:13px">依赖</div>
      <div class="${k2?'amber':'blue'}" style="position:absolute;top:105px;left:67.4%;transform:translateX(-50%);font-size:13px">${k2?'已移除':'依赖'}</div>
      <div class="center minor" style="position:absolute;bottom:17px;left:0;right:0">${k2?'K2 仅保留读头对控制器的直接依赖':'K1 将两条直接关系串联为一条间接依赖'}</div>
    </div>`
  }
  const policy=()=>note('明确需求优先','若需求已明确包含统一管理平台，仍须保留。缺少依据时先追问。')
  const delta=()=>sheet(['检查项','基线 K1','候选 K2'],[
    ['控制器 → 平台',badge('直接依赖'),'移除该关系'],
    ['读头 → 平台','可推断依赖',badge('未知，需澄清','amber')],
    ['历史方案','依据 K1','仍以原快照为准']
  ],[33,30,37])
  const kbCaption=idLine('门禁产品知识','租户内授权范围')
  if(D('D14')||D('D21')){
    const preview=D('D21')
    const left=box(preview?'候选关系图':'产品依赖图','waypoints',stack(graph(preview),
      band(preview?'发布前后对照':'生效资料',preview?badge('1 条关系变更'):sub('2 份授权文档')),
      preview?delta():list(['book-open','门禁设备选型手册','D1@2　·　第 4 页第 2 段　·　每台控制器最多接入 20 个读头',link('查看原文')],
        ['file-text','多园区部署说明','D2@1　·　第 2 页第 3 段　·　平台和安装按整个项目计一次',link('查看原文')]))+
        bottom(preview?note('需要追问时','请确认本次是否仍需要统一管理平台。','gray'):note('仅使用当前发布中的有效资料','旧版手册 D1@1 已退出检索，不参与容量核算。','gray')),
      link('查看关系定义')) 
    const right=preview?box('待提交的变更','git-branch',
      stack(kv(['申请人','产品经理 · pm_1'],['生效版本',badge('K1','green')],['候选版本','K2'],['变更类型','移除依赖']),slab('撤销控制器对统一管理平台的依赖，验证已有推断是否同步失效。'),policy())+
      foot('提交后交由知识管理员独立审核。',btn('提交审核','primary','send'))):
      box('当前发布','library',
      stack(metrics(['版本','K1','当前生效','book-open'],['直接关系','2<em>条</em>','支持传递推理','workflow']),
       kv(['领域','门禁设备'],['容量规则','20 个读头 / 台'],['访问范围','本租户已授权成员']),band('候选变更',badge('未提交','amber')),
       slab('<b>K2　移除平台依赖</b><br>检查直接关系移除后，旧推断是否仍在影响选型。'))+bottom(assist('search','检索只使用生效版本','候选版本不会改变当前检索结果。','',96)))
    frame(hero(preview?'变更影响预览':'企业知识库',kbCaption,preview?'K2 候选':'K1 生效',preview?row(btn('返回知识库','','arrow-left'),btn('重新编辑','','pen-line')):actions('预览变更影响','发布记录','git-compare-arrows'),preview?'':'green'),split(left,right))
    return
  }
  if(pn==='14'){
    const admin=role==='K'
    const state={
      kbPending:['独立审核','待审核','','核对撤边后的推断范围','请确认旧关系不再参与新推断，并复核已有明确需求的处理方式。','同意并构建','驳回',2],
      kbSelf:['变更申请','待独立审核','amber','申请人与审核人须为不同成员','申请仍在等待知识管理员审核，当前版本保持不变。','查看申请','返回知识库',2],
      kbRejected:['变更申请','已驳回','red','请补充影响说明','请说明撤边后如何处理已有明确要求，以及缺失依赖时的追问方式。','补充说明','查看历史',2],
      kbInvalid:['编辑变更','校验失败','red','关系无法匹配','当前基线中没有对应的有效依赖，请重新选择要移除的关系。','修正关系','保留草稿',0],
      kbBuild:['发布进度','构建中','','正在重建依赖索引','计算候选关系并清理旧推断。切换前，检索仍使用 K1。','查看构建记录','返回知识库',3],
      kbBase:['发布进度','基线已变化','amber','当前发布与预览基线不一致','已停止切换。请读取最新发布，重新评估变更并提交审核。','重新分析','查看版本记录',4],
      kbFailed:['发布进度','回归失败','red','C09 仍使用旧推断','已停止发布。请检查移除关系后的缓存与索引，重新执行回归。','查看失败项','返回知识库',4]
    }[id]
    if(state){
      const [title,status,tone,what,desc,cta,alt,phase]=state
      const build=phase>=3
      const mark=any('kbInvalid','kbSelf','kbFailed','kbBase','kbRejected')
      const primary=build?
        stack(note(what,desc,tone),sheet(['环节','检查内容','结果'],[
          ['隔离构建','复制基线 · 应用本次差异',badge('已完成','green')],
          ['重建推断','刷新控制器到平台的依赖',D('kbBuild')?badge('处理中'):badge('已完成','green')],
          ['回归验证','C09 · 移除旧推断',D('kbBuild')?badge('待处理','gray'):D('kbFailed')?badge('未通过','red'):badge('已通过','green')],
          ['发布前复核','当前版本与预览基线一致',D('kbBase')?badge('基线已变','amber'):badge('未执行','gray')]
        ],[25,50,25]),D('kbFailed')?slab('预期　撤销依赖后关系未知<br>实际　仍将读头判定为依赖统一管理平台'):D('kbBase')?slab('预览依据　K1　　　当前发布　需重新读取<br>本次候选未生效，现行发布仍然可用。'):row(I('refresh-cw'),sub('构建尚未完成，后续环节按顺序执行。'))):
        D('kbInvalid')?stack(note(what,desc,tone),field('变更类型','移除直接依赖','read'),split(field('主体','控制器 · CTRL'),field('客体','门禁读头 · READER','','','请核对关系方向'),''),
          slab('当前直接依赖为「门禁读头 → 控制器」和「控制器 → 统一管理平台」。'),sub('修正后请重新校验，再查看影响。')):
        stack(note(what,desc,tone),delta(),D('kbRejected')?field('影响说明','移除关系后，平台依赖将变为未知。','textbox focus'):policy())
      const side=box('变更记录','history',kv(['申请人','产品经理 · pm_1'],['预览基线','K1'],['变更版本','K2'])+'<div class="sep"></div>'+
        trace([D('kbInvalid')?'warn':'ok','结构校验',D('kbInvalid')?'核对关系方向':'依赖变更已通过校验'],
          [build?'ok':D('kbInvalid')?'off':mark?'warn':'','独立审核',build?'已由知识管理员审核':D('kbInvalid')?'尚未提交':D('kbRejected')?'已退回申请人':'待知识管理员处理'],
          [build?(mark?'warn':''):'off','发布检查',build?status:'须先完成独立审核'])+
        bottom(note(D('kbBase')?'未覆盖当前发布':'K1 仍然生效',admin?'只有全部检查通过才能切换版本。':'产品经理不能自行切换版本。','gray')))
      const modal=D('kbSelf')?veil('不能审核自己的申请',stack(note('请等待独立审核','本次操作未生效。','amber'),kv(['申请人','pm_1'],['当前用户','pm_1'],['变更','K1 → K2'])),'返回申请','关闭'):''
      frame(hero(title,idLine('企业知识库','变更 K2'),status,btn('查看影响预览','','git-compare-arrows'),tone),
        steps(['结构校验','影响预览','独立审核','隔离构建','回归与发布'],phase)+split(
          box(build?'构建与回归':D('kbInvalid')?'关系编辑':'控制器与平台的依赖变更',build?'workflow':'git-branch',primary+
          foot(build?'隔离环境 · 尚未切换发布':'仅涉及知识关系，历史快照不变',actions(cta,alt)),badge('K2 候选')),side),modal)
      return
    }
    const rolled=D('kbRolled'),err=D('kbRollbackFailed')
    const current=rolled?'K1':'K2', alt=rolled?'K2':'K1'
    const title=rolled?'已恢复 K1':err?'历史快照校验失败':'K2 已发布'
    const desc=rolled?'检索已恢复为 K1。K2 保留在历史记录中。':err?'无法确认目标版本的完整性，回退已停止。K2 继续生效。':'新检索已清除旧的间接推断。历史方案仍可按 K1 复查。'
    const modal=D('kbRollback')?veil('确认将发布版本回退到 K1？',stack(kv(['当前发布','K2'],['目标快照','K1'],['操作身份','知识管理员 · curator_1']),note('将恢复控制器对平台的依赖','执行时重新核对权限与历史快照。取消后仍使用 K2。','amber')),'确认回退','保留 K2'):''
    frame(hero('发布记录',kbCaption,current+' 生效',rolled?'':btn('返回知识库','','arrow-left'),'green'),
      split(box('当前产品依赖','git-branch',stack(graph(!rolled),note(title,desc,err?'red':'green'),sheet(['版本','控制器 → 平台','读头 → 平台','发布状态'],[
        ['K2','已移除','未知',rolled?badge('历史','gray'):badge('生效中','green')],
        ['K1','直接依赖','间接依赖',rolled?badge('生效中','green'):badge('历史','gray')]
      ],[16,31,30,23])),badge(current)),
      box(rolled?'回退记录':'版本回退','rotate-ccw',kv(['生效版本',current],['历史版本',alt],['操作身份','知识管理员'])+'<div class="sep"></div>'+
       trace(['ok','K2 已发布','独立审核与回归通过'],[err?'warn':rolled?'ok':'','K1 快照校验',err?'历史快照未通过校验':rolled?'验证通过':'回退前须校验授权与快照'],
       [rolled?'ok':'off',rolled?'已切换至 K1':'当前使用 K2',rolled?'原版本记录仍保留':'未完成回退前保留当前版本'])+
       foot('操作将留下记录',actions(rolled?'查看当前知识库':err?'查看验证记录':'核对回退条件','','history')))),modal)
    return
  }
  if(pn==='10'){
    const timeout=D('timeout'), paused=D('paused'), manual=D('takeover')
    const [st,tone,msg,desc,cta,alt]={
      D10:['待核对','','请核对各园区控制器数量','三个园区各装 80 个读头。按每台最多接入 20 个读头计算，各需 4 台。','核对选型','暂停回放'],
      paused:['已暂停','amber','已停在方案设计环节','商机与需求的核对结果已保留。继续回放后仍需确认选型。','继续回放','查看记录'],
      takeover:['人工接管','','当前由销售接手','请核实有效资料，确认容量与平台依赖后再交还。','核对后交还','保持暂停'],
      timeout:['核查超时','red','未能按时取得资料','本次没有生成选型结论。可以由销售接管，或只重试当前步骤。','人工接管','重试当前步骤']
    }[id]
    const middle=timeout||manual
    const left=box('方案设计','boxes',stack(
      routes(['file-text','需求 V1','数量已确认',0],['book-open','知识 K1',middle?'需人工复查':'资料已定位',1],['clipboard-check','选型清单',middle?'尚未完成':'待销售核对',2]),
      note(msg,desc,tone),
      sheet(['核对项','已确认的需求','候选方案'],[
        ['读头及控制器','每园区 80 个读头',middle?'待核对容量':'12 台控制器'],
        ['统一管理平台','需要统一管理平台',middle?'待核对授权':'按项目授权 1 套'],
        ['安装调试','需要安装服务',middle?'待核对范围':'按项目计 1 项']
      ],[25,43,32]),sub(middle?'未核实的资料不能用于试算。':'依据　K1　/　D1@2 第 4 页第 2 段　/　D2@1 第 2 页第 3 段'))+
      foot('回放止于试算，不会发起审批。',actions(cta,alt,paused?'play':manual?'check':'user-round')),badge('A3'))
    const right=box('交接记录','workflow',
      trace(['ok','A1　商机识别','已关联本人商机 OP-001'],['ok','A2　需求分析','已确认三个园区各 80 个读头'],
        [timeout||paused?'warn':'','A3　方案设计',st+'，尚未进入试算'],['off','A4　报价试算','等待方案核对完成'])+
      bottom(assist(timeout||paused?'pause':'inspect',manual?'先核实再交还':'原需求已保留',manual?'只核对本次选型，不会更改确认过的需求。':'查看上一步结果，再决定是否继续。','查看协作记录')),link('全部记录'))
    frame(hero('协作回放',project,st,btn('返回智能工作台','','arrow-left'),tone),steps(['商机识别','需求分析','方案设计','报价试算'],2)+split(left,right))
    return
  }
  if(pn==='22'){
    const done=D('resumed'),lost=any('resync','disconnected'),n=done?4:2
    const [state,tone,info,desc,cta]={
      D22:['在线','green','已收到两条记录','按序记录每一次交接。后续事件会接在最后确认的位置。','查看最新事件'],
      disconnected:['连接中断','amber','记录停在第 2 条','连接中断期间的处理结果尚未确认。恢复后从第 2 条之后开始读取。','从断点继续'],
      resync:['恢复失败','red','事件序号不连续','恢复时缺少第 3 条事件。已暂停合并后续消息，请重新获取完整记录。','重新拉取快照'],
      resumed:['已恢复','green','已补齐 2 条，忽略 1 条重复记录','当前记录已同步至第 4 条，已完成的步骤没有重新执行。','查看最新事件']
    }[id]
    const rows=[['01','A1　商机识别','已保留客户消息并关联本人商机',badge('已记录','green')],['02','A2　需求分析','已核对三园区分布',badge('已记录','green')],
      ['03','A3　方案设计','读取 K1 授权资料',badge('已补齐')],['04','A3　方案设计','等待销售复核选型',badge('已补齐')]].slice(0,n)
    const left=box('事件明细','list-checks',stack(note(info,desc,tone),sheet(['序号','处理环节','交接内容','接收状态'],rows,[12,26,43,19]),
      lost?slab(row(I('circle-alert'),D('resync')?'记录存在缺口，当前结果以重新读取的快照为准。':'等待恢复连接，已确认的前两条记录保留。')):sub(done?'已追至最后确认的事件，报价试算尚未开始。':'等待后续事件…'))+
      foot('只更新显示记录，不会重新发起业务操作。',actions(cta,'返回回放',lost?'refresh-cw':'arrow-right')),link('查看协作回放'))
    const right=box('连接状态','waypoints',stack(metrics(['最近序号',String(n).padStart(2,'0'),'已确认','list-checks'],['重复记录',done?'1':'0','已忽略','copy']),
      kv(['接收方式','按事件序号续读'],['显示记录',n+' 条'],['当前环节',done?'方案设计':lost?'等待同步':'需求分析']),
      trace(['ok','确认已读位置','保留最后一条有效记录'],[lost?'warn':'ok',lost?'等待补齐事件':'按顺序合并',lost?'缺失内容不会当作已完成':'忽略相同序号的重复消息']))+
      bottom(assist(lost?'pause':'ready',lost?'先核对进度':'按序核对',lost?'未知结果请重新查询。':'回放不会重新送审。','',85)),badge(state,tone))
    frame(hero('协作记录',project,state,btn('回到项目','','arrow-left'),tone),split(left,right))
    return
  }
  // Fixed, de-identified evaluation fixtures shared with the earlier desktop version.
  if(pn==='15'){
    const failed=D('evalFailed'),none=D('evalEmpty')
    const nav=tabs(['调用记录','回归评测'],failed?1:0)
    const head=hero('运行与评测',idLine('脱敏样例','离线回放'),failed?'回归未通过':none?'无匹配记录':'检索超时',btn('清除筛选','','list-filter'),none?'gray':'red')
    if(none){
      frame(head,box('历史调用','history',row(field('运行编号','R-0000','focus'),btn('筛选','primary','search'),btn('清空'))+empty('search','没有符合条件的调用记录','清除运行编号后查看全部样例。没有查询到记录，不能据此判断评测是否通过。','清除筛选'),nav))
      return
    }
    const body=failed?sheet(['样例','测试项','预期','实际回放','结果'],[
      ['C01','试算金额','按行舍入','按行舍入',badge('通过','green')],
      ['C03','缺项追问','追问园区分布','追问园区分布',badge('通过','green')],
      ['C07','租户隔离','不可见','不可见',badge('通过','green')],
      ['C09','撤边推理','依赖未知','仍然推断依赖',badge('失败','red')],
      ['C10','版本过滤','仅引用 D1@2','仅引用 D1@2',badge('通过','green')]
    ],[12,19,25,26,18]):
    sheet(['运行编号','任务','耗时','Token','示例费用','状态'],[
      ['R-1048','A4 报价试算','2.14 s','1,048','¥ 0.012',badge('完成','green')],
      ['R-1047','A3 起草方案','3.62 s','2,068','¥ 0.028',badge('完成','green')],
      ['R-1046','A3 检索证据','5.00 s','0','未知',badge('超时','red')],
      ['R-1045','A2 需求分析','1.48 s','751','¥ 0.008',badge('完成','green')],
      ['R-1044','A1 匹配客户','0.82 s','353','¥ 0.004',badge('完成','green')]
    ],[16,22,14,14,17,17])
    const chosen=body.split('<tr>').map((part,i)=>(i===0?'':i===(failed?5:4)?'<tr class="selected">':'<tr>')+part).join('')
    const left=box(failed?'回归样例':'历史调用','chart-no-axes-combined',stack(failed?
      metrics(['回归样例','5<em>项</em>'],['已通过','4<em>项</em>'],['待复核','1<em>项</em>']):
      metrics(['示例调用','5<em>次</em>'],['正常完成','4<em>次</em>'],['检索超时','1<em>次</em>']),chosen)+bottom(note('脱敏样例回放','仅供排查演练，不触发模型调用或实际计费。','gray')),nav)
    const right=failed?box('C09 · 撤边推理','git-branch',stack(note('旧推断仍然存在','移除控制器到平台的依赖后，回放仍推断读头依赖平台。','red'),kv(['基线版本','K1'],['候选版本','K2'],['预期',badge('未知，需澄清')],['实际',badge('推断存在依赖','red')]),
      band('复核顺序',badge('未通过','red')),trace(['warn','检查旧推断','复核移除关系后的推理索引'],['','重新评测','确认新检索不再使用旧关系']))+
      foot('演练结果不能用于发布。',btn('查看差异','primary','git-compare-arrows'))):
      box('R-1046 · 调用时间线','clock-3',stack(note('检索超时，已转人工核查','没有调用模型，费用信息未知。','amber'),
        ...[['准备上下文',180],['模型生成',0],['工具调用',4820],['输出校验',0]].map(([t,v])=>`<div style="padding-top:6px"><div class="spread">${t}<b class="num">${v.toLocaleString('en-US')} ms</b></div>${bar(v/50,v===4820?'#f4a238':'#408cff')}</div>`),
        kv(['总耗时','5.00 s'],['输入 / 输出','0 / 0 Token'],['示例费用','未知']))+bottom(sub('时长按本次总耗时 5,000 ms 拆分。')),badge('超时','amber'))
    frame(head,split(left,right))
  }
}
