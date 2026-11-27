"""Public edition of the tables-of-contents browser: links to local PDFs are replaced by
links to the page of the online facsimile. Works on a copy of the existing HTML (read-only).
Usage: python3 generer_sommaires_publics.py <project_root> <output.html>"""
import json,sys,re
from pathlib import Path
proj=Path(sys.argv[1]); out=Path(sys.argv[2])
h=(proj/'EcoMedia - Sommaires du corpus.html').read_text(encoding='utf-8')
so=json.loads((proj/'ecomedia-transformers/docs/assets/data/sources_online.json').read_text()); ia=so['archive_org']; wsw=so['wechselwirkung_eperiodica']
n={'ia':0,'eper':0,'lgo':0,'autres':0}
def rep(m):
    f=m.group(2)
    if f in ia: n['ia']+=1; return 'IA:'+ia[f]
    if f in wsw: n['eper']+=1; i=wsw[f]; return f"EP:{i['year']}:{i['band']}:{i['start_page']}"
    if '_LaGueuleOuverte_' in f: n['lgo']+=1; return 'LGO:%03d'%int(f.split('_LaGueuleOuverte_')[1].split('.')[0])
    n['autres']+=1; return ''
h=re.sub(r'corpus/pdfs/([A-Za-z_]+)/([^"\\]+?\.pdf)',rep,h)
a='const href = encodeURI(p) + `#page=${pageNum}`;'; assert a in h
h=h.replace(a,'''const q = p.split(":"); let href = "";
  if (q[0] === "IA") href = `https://archive.org/details/${q[1]}/page/n${pageNum - 1}/mode/1up`;
  else if (q[0] === "EP") href = `https://www.e-periodica.ch/digbib/view?pid=wsw-001:${q[1]}:${q[2]}::${Number(q[3]) + pageNum - 1}`;
  else if (q[0] === "LGO") href = `https://archivesautonomies.org/IMG/pdf/ecologieradicale/lagueuleouverte/lagueuleouverte-n${q[1]}.pdf#page=${pageNum}`;''')
h=h.replace('title="Open PDF at page','title="Open the online facsimile at page')
assert 'corpus/pdfs' not in h
out.write_text(h,encoding='utf-8'); print(n,round(out.stat().st_size/1e6,2),'Mo')
