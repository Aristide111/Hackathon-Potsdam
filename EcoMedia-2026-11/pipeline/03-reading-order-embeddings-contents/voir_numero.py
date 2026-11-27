"""Make a local static review page using available whole-issue checkpoints."""
import base64
import json
from pathlib import Path
import subprocess
import sys
from urllib.parse import quote

out=Path(sys.argv[1]).resolve()
project=out.parents[2]
manifest=json.loads((out/"manifeste.json").read_text())
filename=out.name+".pdf"
pdf=next((project/"corpus"/"pdfs").glob("*/"+filename))
preamble=[]
for n in manifest["toc_page_pdf"]:
    path=out/"sommaire"/f"{n:04}.corrige.json"
    if not path.exists():
        path=out/"sommaire"/f"{n:04}.json"
    if path.exists():
        r=json.loads(path.read_text())
        preamble.append(dict(page=n,rows=r["answer"]["rows"]))
pages=[]
def pdf_href(n):
    return "../../../"+quote(pdf.relative_to(project).as_posix())+f"#page={n}"
pics={}
for n in set(manifest["toc_page_pdf"]+[98]):
    if 1<=n<=manifest["pages_total"]:
        jpg=subprocess.check_output(["/opt/homebrew/bin/pdftoppm","-f",str(n),"-l",str(n),"-singlefile",
                  "-cropbox","-scale-to","1100","-jpeg",str(pdf)])
        pics[n]=base64.b64encode(jpg).decode()
for path in sorted((out/"corps").glob("????.json")):
    row=json.loads(path.read_text())
    n=row["page_pdf"]
    pages.append(dict(page=n,folio=row["answer"].get("folio"),units=row["answer"]["units"],
                      url=pdf_href(n),image=pics.get(n)))
data=json.dumps(dict(issue=filename,manifest=manifest,pages=pages,toc=preamble,
                     toc_images={n:pics.get(n) for n in manifest["toc_page_pdf"]}),ensure_ascii=False).replace("<","\\u003c")
html="""<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>EcoMedia · Numéro entier</title><style>
*{box-sizing:border-box}body{margin:0;background:#edf2ed;color:#17362c;font:15px/1.5 system-ui,sans-serif}
header{background:#173d35;color:white;padding:1rem 2rem}h1{margin:0;font-size:23px}
main{max-width:1180px;margin:auto;padding:1rem}section,article{background:white;border:1px solid #c8d8ce;border-radius:6px;padding:.7rem 1rem;margin:.5rem 0}
picture img{width:100%;max-width:600px;display:block;margin:.5rem 0}article h3{margin:0;font-size:16px}.genre{display:inline-block;background:#dcece3;padding:.15rem .45rem;border-radius:.3rem}
a{color:#145c49}summary{cursor:pointer}select{font:inherit;margin:.3rem .6rem;padding:.3rem}
</style><header><h1>EcoMedia · Traitement d’un numéro complet</h1><p id="status"></p></header>
<main><section><details><summary>Sommaire extrait</summary><div id="toc"></div></details></section>
<section><label>Page PDF <select id="page"></select></label><label>Genre <select id="filter"></select></label>
<p><a id="pdf" target="_blank" rel="noopener">Ouvrir la page dans le PDF</a></p><picture id="picture"></picture><div id="units"></div></section></main>
<script>
const data=/*DATA*/ {};
const el=id=>document.getElementById(id);
function tag(name,value){const node=document.createElement(name);node.textContent=value;return node;}
el("status").textContent=data.issue+" · "+data.manifest.pages_processed+" / "+data.manifest.pages_total+" pages · relevé "+data.manifest.updated;
for(const item of data.toc){
 const area=tag("details",""), title=tag("summary","Page PDF "+item.page+" · "+item.rows.length+" rangées");
 area.append(title);
 const img=tag("img","");img.src="data:image/jpeg;base64,"+data.toc_images[item.page];img.alt="Sommaire";img.style.maxWidth="600px";area.append(img);
 const list=tag("ul","");
 for(const r of item.rows)list.append(tag("li",[r.folio,r.section,(r.titles||[]).join(" · ")].filter(Boolean).join(" · ")));
 area.append(list);el("toc").append(area);
}
el("filter").add(new Option("Tous les genres",""));
for(const genre of data.manifest.genre_values)el("filter").add(new Option(genre,genre));
function render(){
 const selection=data.pages[Number(el("page").value)];
 el("units").replaceChildren();el("picture").replaceChildren();
 el("pdf").hidden=!selection;
 if(!selection){el("units").textContent="Premiers résultats en cours.";return;}
 el("pdf").href=selection.url;
 if(selection.image){const img=tag("img","");img.alt="Fac-similé";img.src="data:image/jpeg;base64,"+selection.image;el("picture").append(img);}
 const filter=el("filter").value;
 for(const u of selection.units){
  if(filter&&u.genre!==filter)continue;
  const item=tag("article","");
  const genre=tag("span",u.genre||"genre indéterminé");genre.className="genre";
  item.append(tag("h3",u.title||"Sans titre"),genre);
  if(u.genre_imprime)item.append(tag("p","Mention imprimée · "+u.genre_imprime));
  if(u.authors?.length)item.append(tag("p",u.authors.join(", ")));
  if(u.reviewed_work_authors?.length)item.append(tag("p","Ouvrage recensé · "+u.reviewed_work_authors.join(", ")));
  if(u.boundary_note)item.append(tag("p",u.boundary_note));
  const evidence=tag("details","");evidence.append(tag("summary","Lignes sources"));
  for(const l of u.lines||[])evidence.append(tag("p",l.id+" · "+l.text));
  item.append(evidence);el("units").append(item);
 }
}
function selectPages(){
 const filter=el("filter").value,old=el("page").value;
 el("page").replaceChildren();
 for(const [i,p] of data.pages.entries())if(!filter||p.units.some(u=>u.genre===filter))
  el("page").add(new Option(p.page+(p.folio!=null?" · folio "+p.folio:""),i));
 if([...el("page").options].some(o=>o.value===old))el("page").value=old;
 render();
}
el("page").addEventListener("change",render);el("filter").addEventListener("change",selectPages);selectPages();
</script></html>"""
target=out/"Numéro EcoMedia.html"
temp=target.with_suffix(".tmp")
temp.write_text(html.replace("/*DATA*/ {}",data))
temp.replace(target)
print(target)
