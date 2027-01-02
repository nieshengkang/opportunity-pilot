"""Portable single file and named scene entries."""
import base64
import json
import re
from pathlib import Path

P=Path(__file__).resolve().parent
ROOT=P.parent
html=(P/"index.html").read_text("utf-8")
def inline_css(m):
    css=(P/m[1]).read_text("utf-8")
    for file in ("tokens.css","base.css"):
        css=css.replace('@import url("./'+file+'");',(ROOT/"03-system"/file).read_text("utf-8"))
    return "<style>"+css+"</style>"

images={}
for folder in ("02-ip","04-poses","03-system/assets"):
    for f in (ROOT/folder).glob("*"):
        if f.stem not in "pilot inspect ready pause reader board platform kit".split(): continue
        mime="svg+xml" if f.suffix==".svg" else "png"
        images[f.stem]="data:image/"+mime+";base64,"+base64.b64encode(f.read_bytes()).decode()

def inline_js(m):
    js=(P/m[1]).read_text("utf-8")
    if m[1]=="desk.js":
        js="const offlineImages="+json.dumps(images)+";\n"+js
        js=js.replace("../03-system/assets/${src[i]}.svg","${offlineImages[src[i]]}")
        js=js.replace("../${pose?'04-poses/'+pose:'02-ip/pilot'}.png","${offlineImages[pose||'pilot']}")
    return "<script>"+js.replace("</script>",r"<\/script>")+"</script>"

html=re.sub('<link rel="stylesheet" href="([^"]+)">',inline_css,html)
html=re.sub('<script src="([^"]+)"></script>',inline_js,html)
shot=ROOT/"01-screens/D04.png"
html=html.replace("../01-screens/D04.png","data:image/png;base64,"+base64.b64encode(shot.read_bytes()).decode())
(ROOT/"pilot.html").write_text(html,"utf-8")
catalog=json.loads((P/"catalog.json").read_text("utf-8"))
for name,label,task in catalog["primary"]+catalog["states"]:
    folder=ROOT/("01-screens" if name.startswith("D") else "05-states")
    page=(P/"index.html").read_text("utf-8").replace('<html lang=',f'<html data-scene="{name}" lang=')
    page=page.replace('<script src="','<script src="../06-prototype/').replace('../06-prototype/../03-system/','../03-system/')
    page=page.replace('../01-screens/D04.png',name+'.png')
    (folder/(name+".html")).write_text(page,"utf-8")

# Gallery and scene files always share the same ordered list.
index=ROOT/"index.html"
header=index.read_text("utf-8").split('<div class="gallery">')[0]
def grid(rows,directory):
    out=['<div class="gallery">']
    for name,label,_ in rows:
        path=directory+"/"+name
        title=(name+"　" if name.startswith("D") else "")+label
        out.append(f'<a href="{path}.html"><img width="1440" height="1000" src="{path}.png" alt="{label}界面"><b>{title}</b></a>')
    return "\n".join(out+['</div>'])
index.write_text(header+grid(catalog["primary"],"01-screens")+'\n<h2 id="states">二级状态和恢复</h2>\n'+grid(catalog["states"],"05-states")+'\n</div></html>\n',"utf-8")
