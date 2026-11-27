"""Generate the standalone display for the shared-folio test."""
import base64
from html import escape
import json
from pathlib import Path
import subprocess
import sys
from urllib.parse import quote

pilot=Path(sys.argv[1]).resolve()
project=pilot.parents[1]
sections=[]
for row in map(json.loads,(pilot/"subdivisions-elargies.jsonl").open()):
    source=project/"corpus/pdfs/Coevolution_Quarterly"/row["filename"]
    link="../../"+quote(source.relative_to(project).as_posix())+f'#page={row["page_pdf"]}'
    page=str(row["page_pdf"])
    image=subprocess.check_output(["/opt/homebrew/bin/pdftoppm","-f",page,"-l",page,"-singlefile","-cropbox","-scale-to","1350","-jpeg",str(source)])
    entries=[]
    for unit in row["answer"]["units"]:
        author=", ".join(unit.get("authors",[]))
        proof="<br>".join(escape(l["ref"]+" · "+l["text"]) for l in unit.get("resolved_lines",[]))
        proof=proof or "Aucune ligne OCR citée."
        entries.append(f"""<article><strong>{escape(unit["label"])}</strong>
<span class="byline">{escape(author)}</span><small>{escape(unit["kind"])} · {escape(unit.get("location",""))}</small>
<details><summary>Preuves</summary>{proof}</details></article>""")
    sections.append(f"""<section>
<h2>Printemps {row["year"]} · folio {row["printed_folio"]} · <a href="{link}">PDF p. {page}</a></h2>
<p>{escape(row["toc_row"])}</p>
<p>Sommaire en page PDF {row.get("toc_page_pdf", "?")}. {escape(row.get("error", ""))}</p><div class="columns"><img alt="Fac-similé" src="data:image/jpeg;base64,{base64.b64encode(image).decode()}">
<div>{''.join(entries)}<details><summary>Intitulés de contrôle issus du sommaire</summary>{escape(' · '.join(row["expected"]))}</details></div></div></section>""")
(pilot/"Subdivisions EcoMedia - test elargi.html").write_text("""<!doctype html><html lang="fr"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>EcoMedia · Sous-entrées de sommaire</title>
<style>body{margin:0;background:#ebf1ec;color:#19352b;font:15px/1.45 system-ui,sans-serif}
header{background:#173d35;color:white;padding:1rem 2rem}h1{margin:0}main{max-width:1220px;margin:auto;padding:1rem}
section{margin:1rem 0;background:white;border:1px solid #c9d9cf;border-radius:6px;padding:1rem}.columns{display:grid;grid-template-columns:1fr 1fr;gap:14px;align-items:start}
img{width:100%;height:auto}article{padding:.75rem;border:1px solid #d5e0d9;border-radius:5px;margin-bottom:.6rem}summary{cursor:pointer}
a{color:#145c49}.byline,small{display:block;color:#405c4e}.byline:empty{display:none}@media(max-width:700px){.columns{grid-template-columns:1fr}}</style>
<header><h1>EcoMedia · Un folio, plusieurs textes</h1></header><main>"""+"".join(sections)+"</main></html>")
print(len(sections),"fac-similés")
