// Local-only proof viewer. The catalog is a classic script to support file://.
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const all = selector => [...document.querySelectorAll(selector)];
  const icons = {
    menu:'M3 5h18v14H3z M9 5v14', search:'M17 10.5A6.5 6.5 0 1 1 4 10.5a6.5 6.5 0 1 1 13 0 M15 15l5 5',
    left:'M15 6l-6 6 6 6', right:'M9 6l6 6-6 6', close:'M6 6l12 12 M18 6L6 18',
    info:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M12 11v5 M12 7.5v.25',
    split:'M3 4h7v16H3z M14 4h7v16h-7z', out:'M13 4h7v7 M20 4L10 14 M9 5H4v15h15v-5',
    expand:'M4 9V4h5 M15 4h5v5 M4 15v5h5 M20 15v5h-5',
    plus:'M5 12h14 M12 5v14', minus:'M5 12h14'
  };
  function icon(key,size=18) {
    return '<svg aria-hidden="true" width="'+size+'" height="'+size+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8"><path d="'+icons[key]+'"/></svg>';
  }
  all('[data-icon]').forEach(el => el.insertAdjacentHTML('afterbegin',icon(el.dataset.icon)));
  function elem(tag, text='', cls='') {
    const node=document.createElement(tag);
    node.textContent=text; node.className=cls;
    return node;
  }
  const screens = globalThis.catalog;
  if (!Array.isArray(screens) || !screens.length) {
    $('stage').append(elem('p','未能读取图稿目录。请将图册和 catalog.js 保存在同一目录。','unavailable'));
    return;
  }
  const versions = {a:'原版', b:'Pilot Desk', c:'Atlas'};
  const mobile = matchMedia('(max-width:1030px)');
  const isMain = s => /^D\d+$/.test(s.id);
  const has = key => key==='c' || !!current[key];
  const file = key => (key==='a' ? '../admin-web/' :
    key==='b' ? '../pilot-desk/'+(isMain(current)?'01-screens/':'05-states/') : 'screens/')+
    encodeURIComponent(current.id)+'.png';
  const request = () => {
    let id;
    try { id=decodeURIComponent(location.hash.slice(1)); } catch { return; }
    return screens.find(s=>s.id===id);
  };
  let current=request() || screens.find(s=>s.id==='D08') || screens[0];
  let filtered=screens, type='all', single='c', mode='', zoom=0, panes=[];
  const query=new URLSearchParams(location.search);
  if (['ab','ac','bc','abc'].includes(query.get('compare'))) mode=query.get('compare');
  if (['a','b','c'].includes(query.get('version')) && has(query.get('version'))) single=query.get('version');
  const sidebar = open => {
    $('sidebar').hidden=!open;
    $('toggle').setAttribute('aria-expanded',String(open));
    $('shade').hidden=!open || !mobile.matches;
    document.querySelector('main').inert=!$('shade').hidden;
    if (open) locate();
  };
  function locate() {
    const link=$('list').querySelector('[aria-current]');
    if (link) {
      const box=$('list').getBoundingClientRect(), active=link.getBoundingClientRect();
      if(active.bottom>box.bottom || active.top<box.top) link.scrollIntoView({block:'center'});
    }
  }
  $('toggle').onclick=()=>sidebar($('sidebar').hidden);
  $('shade').onclick=()=>sidebar(false);
  mobile.addEventListener('change',()=>sidebar(!mobile.matches));
  for (const key of ['group','role']) {
    const options=new Set(screens.map(s=>s[key]).filter(Boolean));
    for(const name of options) $(key).add(new Option(name,name));
    $(key).onchange=()=>filter(true);
  }
  function navState() {
    const index=filtered.indexOf(current);
    $('prev').disabled=index<=0;
    $('next').disabled=index<0 || index===filtered.length-1;
    $('count').textContent=index<0?'无匹配场景':(index+1)+' / '+filtered.length+' 张';
  }
  function filter(choose=false) {
    const terms=$('search').value.toLowerCase().trim().split(/\s+/);
    const kept=screens.filter(s=>{
      if(type!=='all' && (type==='main')!==isMain(s)) return false;
      if(['group','role'].some(key=>$(key).value && $(key).value!==s[key])) return false;
      const content=[s.id,s.page,s.title,s.role,s.group,s.req,s.summary,s.next].join(' ').toLowerCase();
      return terms.every(term=>content.includes(term));
    });
    const sections=new Map();
    for(const s of kept) {
      if(!sections.has(s.group)) sections.set(s.group,[]);
      sections.get(s.group).push(s);
    }
    filtered=[...sections.values()].flat();
    $('list').replaceChildren();
    for (const [name,items] of sections) {
      $('list').append(elem('h3',name+'  ·  '+items.length));
      for(const s of items) {
        const link=elem('a');
        link.dataset.id=s.id; link.href='#'+encodeURIComponent(s.id);
        link.title=[s.page,s.title,s.role,s.req].join(' · ');
        if (isMain(s)) link.append(elem('b',s.id));
        else link.dataset.state='';
        link.append(elem('span',s.title));
        if(current===s) link.setAttribute('aria-current','page');
        link.onclick=e=>{
          if(e.ctrlKey || e.shiftKey || e.metaKey || e.altKey) return;
          e.preventDefault();
          select(s);
          if(mobile.matches) sidebar(false);
        };
        $('list').append(link);
      }
    }
    if (!filtered.length) $('list').append(elem('p','没有符合条件的画面。请清除筛选或更换关键词。'));
    for (const btn of all('[data-type]')) btn.setAttribute('aria-pressed',String(btn.dataset.type===type));
    if(choose && filtered.length && !filtered.includes(current)) select(filtered[0],true);
    navState();
    locate();
  }
  function reset(){
    $('search').value=$('group').value=$('role').value=''; type='all'; filter();
  }
  $('clear').onclick=reset;
  $('search').oninput=()=>filter(true);
  $('search').onkeydown=e=>{
    if(e.key==='Enter' && !e.isComposing && filtered.length){
      select(filtered[0]); if(mobile.matches) sidebar(false);
    }
  };
  for(const btn of all('[data-type]')) btn.onclick=()=>{type=btn.dataset.type;filter(true)};
  function select(s,replace=false,fromHash=false){
    current=s;
    if(!fromHash && request()!==s) {
      const hash='#'+encodeURIComponent(s.id);
      if(replace) history.replaceState(null,'',hash);
      else location.hash=hash;
    }
    if(!filtered.includes(s)) reset();
    for(const link of all('#list a')){
      if(link.dataset.id===s.id) link.setAttribute('aria-current','page');
      else link.removeAttribute('aria-current');
    }
    navState(); locate(); render();
  }
  window.addEventListener('hashchange',()=>{
    const s=request() || screens.find(s=>s.id==='D08') || screens[0];
    if(s!==current) select(s,false,true);
  });
  function step(delta) {
    const index=filtered.indexOf(current);
    if(index>=0 && filtered[index+delta]) select(filtered[index+delta]);
  }
  $('prev').onclick=()=>step(-1);
  $('next').onclick=()=>step(1);
  function version(k){
    if(!has(k)) return;
    mode=''; single=k; render();
  }
  for(const btn of all('.versions button')) btn.onclick=()=>version(btn.dataset.version);
  function compare(value) {
    mode=value;
    if(mode) sidebar(false);
    render();
  }
  $('compare').onchange=()=>{compare($('compare').value); $('compare').blur()};
  for(const menu of [$('related'),$('detailRelated')]) {
    menu.onchange=()=>{
      const dest=screens.find(s=>s.id===menu.value);
      if(dest) {
        $('details').close();
        menu.blur();
        select(dest);
      }
    };
  }
  function render(){
    if(!has(single)) single='c';
    const missing=['a','b'].filter(k=>!has(k));
    $('missing').textContent=missing.length===2?'仅新版有此场景':missing.length?versions[missing[0]]+'无对应图':'';
    $('code').textContent=current.page;
    $('title').textContent=current.title;
    $('title').title=current.title;
    $('actor').textContent=current.role;
    const related=screens.filter(s=>s.page===current.page);
    for (const menu of [$('related'),$('detailRelated')]) {
      menu.hidden=related.length<=1;
      menu.replaceChildren();
      const label=new Option('同页切换 · '+related.length+' 张','');
      label.disabled=true;
      menu.add(label);
      for (const s of related){
        const option=new Option((isMain(s)?'主屏 · ':'')+s.title,s.id);
        option.disabled=s===current;
        menu.add(option);
      }
      menu.value='';
    }
    $('description').textContent=current.summary || current.title;
    $('source').href='board.html#'+encodeURIComponent(current.id);
    document.title=current.title+' · 商机智航设计图册';
    const keys=Array.from(mode||single).filter(has);
    if(!keys.length) keys.push('c');
    for (const btn of all('.versions button')){
      btn.disabled=!has(btn.dataset.version);
      btn.setAttribute('aria-pressed',String(keys.includes(btn.dataset.version)));
    }
    $('compare').value=keys.length>1?keys.join(''):'';
    $('compare').disabled=missing.length===2;
    for(const option of $('compare').options) {
      option.disabled=!!option.value && [...option.value].some(k=>!has(k));
    }
    $('stage').replaceChildren(); panes=[]; zoom=0;
    for (const k of keys){
      const fig=elem('figure'), caption=elem('figcaption'), view=elem('div','','viewport');
      fig.dataset.version=k;
      const head=elem('span');
      head.append(elem('span','','dot'),versions[k]+(k==='c'?' · 第三版':''));
      const open=elem('a','打开原图'); open.href=file(k); open.target='_blank'; open.rel='noopener';
      open.setAttribute('aria-label','打开'+versions[k]+'原图');
      open.insertAdjacentHTML('beforeend',icon('out',13));
      caption.append(head,open);
      const img=elem('img'); img.alt=versions[k]+' · '+current.title; img.draggable=false;
      img.onload=()=>{if(view.isConnected) layout()};
      img.onerror=()=>{
        open.remove();
        view.replaceChildren(elem('p','未找到 '+img.alt+' 的图稿，请核对本地文件。','unavailable'));
      };
      view.tabIndex=0;
      view.setAttribute('aria-label',img.alt);
      view.append(img); fig.append(view,caption); $('stage').append(fig);
      const pane={view,img}; panes.push(pane); bindPan(pane);
      img.src=file(k);
    }
    layout();
  }
  function layout(at=null){
    for(const {view,img} of panes) {
      if(!img.naturalWidth) continue;
      const frameHeight=view.parentElement.clientHeight-view.nextElementSibling.clientHeight;
      const ratio=zoom || Math.min(view.clientWidth/img.naturalWidth,frameHeight/img.naturalHeight,1);
      img.style.width=Math.floor(img.naturalWidth*ratio)+'px';
      img.style.height=Math.floor(img.naturalHeight*ratio)+'px';
      view.style.maxHeight=zoom?'none':img.style.height;
      view.toggleAttribute('data-zoomed',!!zoom);
      if(at) {
        view.scrollLeft=img.offsetWidth*at.x-view.clientWidth/2;
        view.scrollTop=img.offsetHeight*at.y-view.clientHeight/2;
      }
    }
    $('scale').textContent=zoom?Math.round(zoom*100)+'%':'适应';
    $('smaller').disabled=zoom>0 && zoom<=0.2;
    $('larger').disabled=zoom>=3;
    $('actual').setAttribute('aria-pressed',String(zoom===1));
    $('fit').setAttribute('aria-pressed',String(zoom===0));
  }
  function bindPan({view,img}){
    let press=null;
    img.onpointerdown=e=>{
      if(!e.isPrimary || e.button!==0) return;
      press={x:e.clientX,y:e.clientY,left:view.scrollLeft,top:view.scrollTop,moved:false};
      img.setPointerCapture(e.pointerId);
    };
    img.onpointermove=e=>{
      if(!press || !e.isPrimary) return;
      const x=e.clientX-press.x,y=e.clientY-press.y;
      if(Math.hypot(x,y)>4) press.moved=true;
      if(!press.moved || !zoom || e.pointerType==='touch') return;
      view.classList.add('dragging');
      view.scrollLeft=press.left-x;
      view.scrollTop=press.top-y;
    };
    img.onpointerup=e=>{
      if(!press || !e.isPrimary) return;
      if(!press.moved) {
        const rect=img.getBoundingClientRect();
        zoom=zoom?0:1;
        layout({x:(e.clientX-rect.left)/rect.width,y:(e.clientY-rect.top)/rect.height});
      }
      press=null; view.classList.remove('dragging');
    };
    img.onpointercancel=()=>{press=null;view.classList.remove('dragging')};
    view.onkeydown=e=>{
      if(e.key==='Enter'){e.preventDefault();setZoom(zoom?0:1)}
    };
  }
  function setZoom(value){
    const {view,img}=panes.at(-1);
    const center=(scroll,frame,size)=>frame>=size ? .5 : (scroll+frame/2)/size;
    const x=center(view.scrollLeft,view.clientWidth,img.offsetWidth);
    const y=center(view.scrollTop,view.clientHeight,img.offsetHeight);
    zoom=value; layout({x,y});
  }
  function adjust(delta) {
    const {img}=panes.at(-1);
    const base=zoom || (img.naturalWidth?img.offsetWidth/img.naturalWidth:1);
    setZoom(Math.max(.2, Math.min(3,Math.round(base*(delta>0?1.25:.8)*100)/100)));
  }
  $('larger').onclick=()=>adjust(1); $('smaller').onclick=()=>adjust(-1);
  $('fit').onclick=()=>setZoom(0); $('actual').onclick=()=>setZoom(1);
  new ResizeObserver(()=>layout()).observe($('stage'));
  function detail(){
    $('detailTitle').textContent=current.page+' · '+current.title;
    $('facts').replaceChildren();
    for(const [key,name] of Object.entries({role:'角色',group:'业务',req:'需求依据',trigger:'触发动作',summary:'当前画面',next:'下一步',recovery:'返回与恢复',id:'场景编号'})){
      if(current[key]) $('facts').append(elem('dt',name),elem('dd',String(current[key]).replaceAll('|',' · ')));
    }
    $('details').showModal();
  }
  $('info').onclick=$('description').onclick=detail;
  $('expand').hidden=!document.fullscreenEnabled;
  $('expand').onclick=()=>document.fullscreenElement?document.exitFullscreen():document.body.requestFullscreen();
  document.addEventListener('fullscreenchange',()=>{
    const label=document.fullscreenElement?'退出全屏':'全屏看图';
    $('expand').title=label+'（F）';$('expand').setAttribute('aria-label',label);
  });
  window.addEventListener('keydown',e=>{
    if($('details').open || e.ctrlKey || e.metaKey || e.altKey || e.isComposing) return;
    if(e.key==='Escape' && mobile.matches && !$('sidebar').hidden){sidebar(false);$('toggle').focus();return}
    if(['INPUT','SELECT','TEXTAREA'].includes(e.target.tagName)) return;
    const keys={
      arrowleft:()=>step(-1),arrowright:()=>step(1),1:()=>version('a'),2:()=>version('b'),3:()=>version('c'),
      '+':()=>adjust(1),'=':()=>adjust(1),'-':()=>adjust(-1),'0':()=>setZoom(0),
      m:()=>$('toggle').click(),i:detail,f:()=>$('expand').click(),
      '/':()=>{sidebar(true);$('search').focus();$('search').select()},
      c:()=>compare(mode?'':current.b?'bc':current.a?'ac':''),
      escape:()=>{if(zoom) setZoom(0);else if(mode) version('c')}
    };
    const action=keys[e.key.toLowerCase()];
    if(action) {e.preventDefault();action()}
  });
  filter(); sidebar(!mobile.matches && !mode); render();
})();
