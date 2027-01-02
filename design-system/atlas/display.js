const startD04 = find('workspace').innerHTML
function draw(key){
 r=catalog.find(x=>x.id===key)||catalog[0]
 id=r.id;pn=r.page.slice(1);role=r.user;icn=0
 document.title='商机智航 · '+r.title
 document.querySelectorAll('.scrim').forEach(e=>e.remove())
 if(!window.origTools)window.origTools=$('.tools').innerHTML
 $('.tools').innerHTML=window.origTools
 document.querySelector('link[href="atlas.css"]').disabled=D('D04')
 if(D('D04'))return
 shell()
 if(['08','01','16','17','18','19','02'].includes(pn))sales()
 else if(['10','14','15','21','22'].includes(pn))knowledge()
 else if(['07','24'].includes(pn))delivery()
 else if(['03','09','11','12','20'].includes(pn))requirements()
 else if(['04','05','13'].includes(pn))pricing()
 else if(pn==='25')recovery()
 else review()
}
window.onhashchange=()=>location.reload()
draw(location.hash.substring(1))
