"""Refresh catalog, traceability and shared shell from the approved D04, never modifying D04."""
from pathlib import Path
import json,csv,shutil
d=Path(__file__).resolve().parent
old=d.parent/'pilot-desk'
for src in [old/'02-ip/pilot.png',*[old/'04-poses'/f'{n}.png' for n in ('inspect','pause','ready')]]:
    shutil.copyfile(src,d/'ip'/src.name)
(d/'screens').mkdir(exist_ok=True)
shutil.copyfile(d/'D04.png',d/'screens/D04.png')
html=(d/'D04.html').read_text(encoding='utf8')
fixture=json.loads((d.parents[1]/'fixtures/park.json').read_text(encoding='utf8'))
base=html.split('</script>')[0].replace('</style>', '</style><link rel="stylesheet" href="atlas.css">')
(d/'board.html').write_text(base+'\nq.knowledge='+json.dumps(fixture['knowledge'],ensure_ascii=False)+';</script><script src="catalog.js"></script><script src="atlas.js"></script><script src="knowledge.js"></script><script src="delivery.js"></script><script src="display.js"></script></body></html>',encoding="utf8")

group={f'D{int(n):02}':name for name,nn in [('销售与商机','8 16 17 18 2 19'),('需求与方案','9 11 3 12 20'),('报价与版本','4 5 13'),('审批与进度','26 23 6'),('交付与取件','7 24'),('知识与评测','14 21 15'),('智能协作','10 22'),('身份与恢复','1 25')] for n in nn.split()}
roles=dict(S='销售',T='售前技术',F='财务',P='产品经理',K='知识管理员',X='脱敏回放',O='其他租户',N='未验证')
data=[]
for line in (d/'scenes.txt').read_text(encoding='utf8').splitlines():
    if line.startswith('#') or not line.strip():continue
    page,id,user,req,title,trigger,summary,nxt,recovery=line.split()
    page='D'+page
    data.append(dict(page=page,id=id,user=user,role=roles[user],req=req.replace(',','|'),title=title,trigger=trigger,summary=summary,next=nxt,recovery=recovery,group=group[page],a=(d.parent/'admin-web'/f'{id}.png').is_file(),b=(old/('01-screens' if id==page else '05-states')/f'{id}.png').is_file()))
assert len(data)==len(set(i['id'] for i in data))
assert sum(i['b'] for i in data)==78
assert sum(i['a'] for i in data)==15
(d/'catalog.js').write_text('globalThis.catalog = '+json.dumps(data,ensure_ascii=False,indent=1)+';',encoding='utf8')
def save(path,cols,rows):
    with (d/path).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(cols.split());w.writerows(rows)
save('06-页面清单.csv','page_id platform role title entry task source',[(x['id'],'admin-web','、'.join(dict.fromkeys(i['role'] for i in data if i['page']==x['id'])),x['title'],x['trigger'],x['next'],'index.html#'+x['id']) for x in data if x['id']==x['page']])
save('07-页面状态矩阵.csv','state_id page_id req_ids state trigger result next recovery artifact role gallery',[(x['id'],x['page'],x['req'],x['title'],x['trigger'],x['summary'],x['next'],x['recovery'],'screens/'+x['id']+'.png',x['role'],'index.html#'+x['id']) for x in data])
print(len(data),'scenes')

