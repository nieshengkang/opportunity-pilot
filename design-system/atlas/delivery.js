// Static E09 design scenes. Only the review gallery navigates between these snapshots.
function delivery(){
  const files=[
    ['receipt-text','报价单','quote.html','四项报价明细、折扣和税额'],
    ['boxes','部署方案','proposal.html','分园区配置、平台与安装服务'],
    ['book-open','引用清单','citations.csv','知识版本、授权文档及页段'],
    ['list-checks','文件清单','manifest.json','三份业务附件的大小和校验信息']
  ]
  const menu=['quoteFile','proposalFile','citationFile','manifestFile']
  const selected=menu.indexOf(id)
  const goBack=btn('返回交付中心','','arrow-left')
  const versionNotes=()=>kv(['报价版本','V1'],['批准内容摘要','421cf87c…'],['价表版本','PL-01'],['知识版本','K1'])
  const ribbon=(text,other)=>`<div class="spread">${text}${other}</div>`
  const amount=()=>`<strong class="blue num" style="font-size:24px">${formMoney}</strong>`
  const listFiles=(ready)=>list(...files.map(([icon,title,name,copy])=>[
    icon,title,name+'　·　'+copy,ready?
      row(link('预览','eye'),btn('下载','','download')):badge(name.split('.').at(-1).toUpperCase(),'gray')
  ]))
  const previewHeader=(title,details)=>`<div class="spread"><div><div class="title">${title}</div>${sub('ACME　 /　 三园区门禁项目　 /　 OP-001')}</div>${badge(details)}</div><div class="sep"></div>`
  function preview(){
    if(D('quoteFile')){
      const body=c.lines.map((l,i)=>[labels[i],l.qty+' '+('个台套项'[i]),money(pr.items[i].unit_price_excl_tax),money(l.net),money(l.tax),money(l.gross)])
      return previewHeader('项目报价单','V1　·　人民币 / 元')+
        ribbon('<h3>报价明细</h3>',sub('价表 PL-01　 /　 折扣 8%　 /　 税率 13%'))+
        '<div class="padTop">'+sheet(['产品与服务','数量','未税单价','折后未税','税额','含税小计'],body,[21,11,17,17,15,19],'numeric')+'</div>'+
        '<div class="padTop">'+ribbon(sub('折后未税　¥ '+money(c.net)+'　　 税额　¥ '+money(c.tax)),row('含税合计',amount()))+'</div>'
    }
    if(D('proposalFile')){
      return previewHeader('门禁部署方案','方案 V1　·　K1')+
        stack(ribbon('<h3>分园区配置</h3>',sub('每台控制器最多接入 20 个读头')),siteInfo(),
          slab(ribbon('读头　<b>240 个</b>','控制器　<b>12 台</b>')+
            sub('每个园区独立计算控制器需求，向上取整后合计。')),
          row(square('presentation',1),block('统一管理平台　1 套','三园区共用一套平台授权。'),
              '<span class="grow"></span>',square('settings-2',2),block('安装调试　1 项','按整个项目计一次。')))
    }
    if(D('citationFile')){
      const refs=[['D1@2','门禁设备选型手册','第 4 页 · 第 2 段','每台控制器最多接入 20 台读头。各园区独立配置，控制器数量分别向上取整后相加。仅有读头总数时须追问各园区数量，不可假设平均分配。'],
        ['D2@1','多园区部署说明','第 2 页 · 第 3 段','统一管理项目按一套平台授权，安装调试按整个项目计一次。']]
      return previewHeader('引用清单','知识发布 K1')+
        stack(ribbon('<h3>引用原文</h3>',sub('2 条授权引用　 /　 CSV 阅读视图')),
        ...refs.map(([doc,title,pos,copy],i)=>slab(ribbon(row(glyph('book-open',i),'<h3>'+title+'</h3>',badge(doc)),sub(pos))+
          '<p style="margin-top:13px">'+copy+'</p>')),
        sub('两条引用均来自本次方案采用的 K1 发布版本。'))
    }
    // The manifest has a separate identity. Its files array contains three entries only.
    return previewHeader('文件清单','JSON 阅读视图')+
      stack(ribbon('<h3>随包业务附件</h3>',sub('共 3 项　 /　 大小为演示值')),
        sheet(['文件名','类型','大小（字节）','校验方式'],files.slice(0,3).map(([,title,name],i)=>
          [name,title,['1,234','2,345','456'][i],'SHA-256']),[32,24,22,22]),
        slab(ribbon(row(square('list-checks',2),block('清单文件','manifest.json')),badge('单独登记','gray'))),
        sub('清单按顺序列出报价单、部署方案与引用清单的校验信息，不包含清单自身的校验值。'))
  }
  if(any('revoked','deniedFile')){
    const lost=D('revoked')
    frame(hero('交付文件','交付中心<i></i>访问检查',lost?'下载已中止':'无法预览','',lost?'amber':'gray'),
      box('访问检查','lock-keyhole',empty('pause',lost?'当前身份已无取件权限':'无法查看此内容',
        lost?'本次下载已停止。请核对当前企业和岗位，恢复访问权限后从工作台重新进入。':'链接可能已失效，或当前身份无权访问。请从工作台进入你有权查看的项目。',
        lost?'核对身份':'返回工作台',lost?'返回工作台':'核对身份')+
        note('仅展示当前身份可访问的内容','重新进入时会再次检查权限。','gray')))
    return
  }
  if(D('filePrice')){
    frame(hero('交付文件','交付中心<i></i>有效期检查','价表已过期',goBack,'amber'),
      box('文件访问已暂停','clock-3',empty('pause','下载前，价表已失效',
        '当前版本不再允许预览或下载。请查看版本记录，联系负责人核对当前有效的价格依据。','查看版本记录')+
        note('演示有效期','重新定价需遵循当前有效的价表与审批规则。','amber')))
    return
  }
  if(selected>=0){
    const [icon,title,name]=files[selected]
    const nav=files.map(([n,t,file],i)=>`<div class="row gap" style="padding:15px;border-radius:12px;${selected===i?'background:#eaf3ff;box-shadow:inset 0 0 0 1px #cde3ff':''}">${square(n,i)}<div class="grow"><h3 ${selected===i?'class="blue"':''}>${t}</h3>${sub(file)}</div>${selected===i?badge('预览中'):I('chevron-right',16)}</div>`).join('')
    frame(hero(title+'预览',quote,'只读',actions('下载文件','返回文件列表','download')),
      split(box('文件预览',icon,`<div class="doc">${preview()}</div>`+foot('合成演示，仅用于核对交付内容。',sub(name)),badge('交付包 V1','green')),
        box('同一交付包','package',nav+'<div class="sep"></div>'+kv(['报价版本','V1'],['批准内容摘要','421cf87c…'])+
          '<div class="bottom">'+note('取件时再次核验','仅当前获授权的销售负责人可下载有效版本。')+'</div>',sub('4 份')),'wide grow'))
    return
  }
  if(pn==='24'){
    const failed=D('fileMissing')
    frame(hero('交付文件',quote,failed?'读取失败':'已生成',goBack,failed?'amber':'green'),
      split(box('文件列表','folder-open',stack(
        failed?note('报价单暂时无法读取','本次未取得文件。可重试读取原文件，无需重新申请交付包。','amber'):
        note('可逐项预览或下载','每次打开文件前都会重新核对身份、报价版本和有效期。','green'),
        listFiles(true))+foot(failed?'已有交付包保持不变。':'文件仅供本地取件，不会自动发送。',failed?btn('重试读取','primary','refresh-cw'):badge('共 4 份文件','gray')),badge('V1')),
        box('交付包信息','package-check',assist(failed?'pause':'deliver',failed?'保留原交付包':'文件已备齐',failed?'稍后再试，或返回原文件列表。':'三份业务附件和一份文件清单。','',121)+
          versionNotes()+kv(['含税总额',amount()])+
          '<div class="bottom">'+note('合成演示','实际取件以服务端的有效期与权限检查为准。','gray')+'</div>')))
    return
  }
  const conditions={
    D07:['已批准','green','申请交付','技术与财务均已通过','请核对批准版本和文件范围。提交申请后才会生成交付包。','等待销售申请','尚未生成交付文件'],
    generationFailed:['生成失败','red','重试生成','文件服务暂不可用','本次没有登记完整的交付包。请使用原申请重试，避免重复创建。','生成未完成','保留本次申请，待服务恢复后重试'],
    uncertain:['结果待确认','amber','查询原申请','提交后连接中断','申请结果未知。请先查询原申请，再决定是否重试。','正在确认申请结果','暂不重复提交'],
    completed:['已生成','green','查看交付文件','交付包已生成','当前版本只登记一份交付包。请逐项核对并下载文件。','文件已就绪','已登记一份交付包，共四份文件'],
    expired:['报价过期','red','核对修订条件','报价已过演示有效期','即使此前已批准，也无法申请交付或继续取件。请回到版本记录。','交付已停止','需要有效的新版本'],
    waiting:['审批中','amber','查看审批进度','尚未完成全部审批','财务仍在审核。全部通过后，销售负责人才能申请交付。','等待财务决定','目前不能申请交付包'],
    rejectDelivery:['已驳回','red','创建修订','财务已驳回，当前轮次结束','驳回原因为“需调整折扣”。请修订报价后重新送审。','交付已停止','本版不可生成文件'],
    obsolete:['已被替代','gray','查看当前版本','V1 已被 V2 替代','旧版本不能用于交付。请检查 V2 的内容与本轮审批状态。','旧版本已停用','旧版决定不适用于新版本'],
    creating:['生成中','','查看原申请','申请已受理，正在生成文件','请等待全部文件生成，期间无需再次提交。','正在准备交付包','完成后可在交付文件中取件']
  }
  const [status,tone,cta,msg,desc,milestone,detail]=conditions[id]||conditions.D07
  const done=D('completed'), first=any('D07','deliveryForm'), blocked=any('expired','waiting','rejectDelivery','obsolete')
  const title=done?'已生成文件':blocked?'原报价的交付范围':'交付范围'
  const route=any('waiting','rejectDelivery','obsolete')?'报价 V1':'批准版本 V1'
  const history=D('waiting')?'技术已通过，等待财务审核':D('rejectDelivery')?'财务驳回':D('obsolete')?'历史版本':'技术与财务均通过'
  const right=box('交付进度','route',
    trace([any('waiting','rejectDelivery','obsolete')?'warn':'ok',route,history],
      [first?'':blocked?'off':D('uncertain')?'warn':'ok',first?'等待销售申请':blocked?'申请受限':D('uncertain')?'销售已发起申请':'销售已提交申请',first?'本人确认后生成文件':blocked?'不接受此版本的新申请':D('uncertain')?'尚未收到受理结果':'复用同一申请记录'],
      [done?'ok':first?'off':tone?'warn':'',first?'生成交付包':milestone,first?'申请前不生成正式件':detail])+
    kv(['价表版本','PL-01'],['知识版本','K1'],[blocked?'内容摘要':'批准内容摘要','421cf87c…'])+
    '<div class="bottom">'+assist(done?'deliver':first?'inspect':blocked?'pause':'pilot',done?'可按需取件':first?'核对后再申请':blocked?'先处理阻断项':'保留当前申请',
      done?'取件时会重新核验权限。':first?'交付仅生成文件，不会自动外发。':blocked?'查看状态说明，再回到对应步骤。':'遇到网络中断，请先核对原申请。','',96)+'</div>',link('审批记录'))
  const leftPanel=box(title,'package',stack(note(msg,desc,tone),ribbon(row('<h3>三园区门禁项目</h3>',badge('V1','gray')),row(sub('含税金额'),amount())))+
    listFiles(false)+foot('演示有效期与合成规则，仅供本地复现。',blocked?btn('不可申请交付','disabled','lock-keyhole'):badge(done?'正式包 1 份':first?'尚未生成':'请勿重复申请',done?'green':'gray')),sub('3 份业务附件 + 1 份清单'))
  const modal=D('deliveryForm')?veil('确认申请交付包',stack(
    slab(ribbon('<h3>三园区门禁项目</h3>',badge('已批准','green'))+sub('OP-001　 /　 报价 V1　 /　 批准摘要 421cf87c…')),
    kv(['含税金额',amount()],['交付内容','报价单、部署方案、引用清单、文件清单']),
    note('确认后生成正式文件','使用本次批准的内容，不重新计价，也不会向外部发送。')),'确认申请','取消','primary',625):''
  frame(hero('交付中心',quote,status,actions(cta,blocked?'版本记录':'',first?'package':done?'folder-open':D('generationFailed')?'refresh-cw':'arrow-right'),tone),
    flow(any('waiting','rejectDelivery')?4:D('obsolete')?3:done?6:5)+split(leftPanel,right),modal)
}

