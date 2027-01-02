const tokens=getComputedStyle(document.documentElement);
const palette=['nav','ink','sub','paper','bg','line','blue','tint','green','amber','red','aqua','iris','gold'];
const color=n=>tokens.getPropertyValue('--'+n).trim();
const blocks=palette.map(n=>`<div><i style="background:var(--${n})"></i>--${n}<small>${color(n)}</small></div>`).join('');
const states=['默认','悬停','键盘焦点','按下','禁用','处理中','错误','成功'];
const samples=['','hover','focus','press','','','bad','good'].map((cl,i)=>`<div>${states[i]}<span class="btn ${i<6?'primary':''} ${cl}" ${i===4?'style="opacity:.55"':''}>${['提交审批','提交审批','提交审批','提交审批','提交审批','提交中…','提交失败','已送审'][i]}</span></div>`).join('');
const marks=`<div class="brand">${brand}<strong>商机智航</strong></div>`;
$('#spec').innerHTML=panel('标志',`<div class="logos">${marks+marks}</div>`)+
 panel('基础色、语义色和图表',`<div class="palette pad">${blocks}</div>`)+
 panel('交互状态',`<div class="samples pad">${samples}</div><div class="fields pad" inert><label>折扣率（%）<input value="8" name="rate" autocomplete="off"></label><label>折扣率（%）<input name="invalid" aria-invalid="true" value="11" autocomplete="off"><small class="negative">请输入 0 至 10 的折扣。</small></label><label>确认数量<input name="qty" value="240" autocomplete="off" disabled></label></div>`)+
 split(panel('文字与数值',pad('<h1>三园区门禁项目</h1><h2>报价明细</h2><p>先核对数量和预算，再提交审批。</p>'+line('含税总额',yen(calc().gross)))),panel('审批状态',pad(`<div class="row">${badge('草稿')}${badge('待审批','warn')}${badge('已批准','good')}${badge('已驳回','bad')}</div>`+note('旧版本只能查看。','warn'))))+
 panel('界面图标',`<div class="symbols pad">${Object.keys(glyphs).map(n=>`<div>${ico(n)}<small>${n}</small></div>`).join('')}</div>`);
