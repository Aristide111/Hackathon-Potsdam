"""Public edition of the EcoMedia bibliography of reviewed books: same standalone HTML browser,
but every reference to a periodical page points to the online facsimile (archive.org for the
Whole Earth family, e-periodica for Wechselwirkung, archivesautonomies.org for La Gueule ouverte) and no link targets a local PDF.
Read-only on the source folder. Usage: python3 generer_biblio_publique.py <project_root> <output.html>"""
import json,sys,re,importlib.util
from pathlib import Path
proj=Path(sys.argv[1]); out=Path(sys.argv[2])
spec=importlib.util.spec_from_file_location('g',proj/'EcoMedia - bibliographie recensee/generer_html_biblio.py'); g=importlib.util.module_from_spec(spec); spec.loader.exec_module(g)
html,n=g.build_html(proj,ssd_mode=False)
so=json.loads((proj/'ecomedia-transformers/docs/assets/data/sources_online.json').read_text())
ia=so['archive_org']; wsw=so['wechselwirkung_eperiodica']
i=html.index('const DATA = ')+len('const DATA = '); data,end=json.JSONDecoder().raw_decode(html[i:].replace('<\\/','</'))
raw_len=len(json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('</','<\\/'))
stats={'ia':0,'eper':0,'sans':0,'pdf_locaux_retires':0}
def url(stem,pg):
    f=stem+'.pdf'
    if f in ia and pg: stats['ia']+=1; return f'https://archive.org/details/{ia[f]}/page/n{pg-1}/mode/1up'
    if '_LaGueuleOuverte_' in stem and pg:
        stats['lgo']=stats.get('lgo',0)+1
        return f"https://archivesautonomies.org/IMG/pdf/ecologieradicale/lagueuleouverte/lagueuleouverte-n{int(stem.split('_LaGueuleOuverte_')[1]):03d}.pdf#page={pg}"
    info=wsw.get(f) or wsw.get(stem.replace('_Wechselwirkung','')+'.pdf')
    if info and pg: stats['eper']+=1; return WSW(info,pg)
    stats['sans']+=1; stats.setdefault('ex',[]).append(stem) if len(stats.get('ex',[]))<3 else None; return ''
def WSW(info,pg): return f"https://www.e-periodica.ch/digbib/view?pid=wsw-001:{info['year']}:{info['band']}::{info['start_page']+pg-1}"
for r in data['rows']:
    if r[8]: stats['pdf_locaux_retires']+=1; r[8]=''
    for c in r[9]: c[2]=url(c[0],c[1])
payload=json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('</','<\\/')
html=html[:i]+payload+html[i+raw_len:]
a='href="${encodeURI(c[2])}#page=${c[1]}"'; assert a in html; html=html.replace(a,'href="${esc(c[2])}"')
html=html.replace('<option value="local_pdf">Has local PDF (Livres-PDF/)</option>','')
html=html.replace('</header>','<p style="margin:.4rem 0 0;color:#cfe4da;font-size:.8rem">Public edition: page references open the online facsimile (Internet Archive, e-periodica, archivesautonomies.org). Book links point to Internet Archive, HathiTrust or a library catalogue; many titles are available for controlled lending only. Automatic extraction and alignment, not yet audited.</p></header>',1)
assert 'corpus/pdfs/' not in html and 'Livres-PDF/' not in html.replace('Livres-PDF/)','')
out.write_text(html,encoding='utf-8'); print(n,'livres',stats,round(out.stat().st_size/1e6,2),'Mo')
