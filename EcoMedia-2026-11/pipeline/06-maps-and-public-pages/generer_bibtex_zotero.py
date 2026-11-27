"""BibTeX for a shared Zotero library of the books reviewed in the EcoMedia periodicals.
Adds tags (periodical, alignment status, digitization status) and a note listing each review
with its reviewer and a link to the online facsimile page. No local path.
Usage: python3 generer_bibtex_zotero.py <project_root> <output_dir>"""
import json,sys,re,unicodedata
from pathlib import Path
proj=Path(sys.argv[1]); out=Path(sys.argv[2])
so=json.loads((proj/'ecomedia-transformers/docs/assets/data/sources_online.json').read_text()); ia=so['archive_org']; wsw=so['wechselwirkung_eperiodica']
def url(stem,pg):
    f=stem+'.pdf'
    if not pg: return ''
    if f in ia: return f'https://archive.org/details/{ia[f]}/page/n{pg-1}/mode/1up'
    if '_LaGueuleOuverte_' in stem: return f"https://archivesautonomies.org/IMG/pdf/ecologieradicale/lagueuleouverte/lagueuleouverte-n{int(stem.split('_LaGueuleOuverte_')[1]):03d}.pdf#page={pg}"
    i=wsw.get(f)
    return f"https://www.e-periodica.ch/digbib/view?pid=wsw-001:{i['year']}:{i['band']}::{i['start_page']+pg-1}" if i else ''
def esc(s): return re.sub(r'([&%$#_])',r'\\\1',str(s).replace('\\','').replace('{','(').replace('}',')'))
def name(a):
    if isinstance(a,dict): a=a.get('name') or ''
    return str(a).strip()
def key(r,n):
    a=names(r); s=(a[0].split(',')[0].split()[-1] if a and a[0] else 'anon')
    s=re.sub(r'[^a-z]','',unicodedata.normalize('NFKD',s).encode('ascii','ignore').decode().lower()) or 'anon'
    y=re.search(r'\d{4}',str(r.get('canonical_year') or '')); return f"{s}{y.group(0) if y else 'nd'}_{n:05d}"
def names(r):
    out=[]
    for a in (r.get('canonical_authors') or []):
        a=name(a)
        if not a: continue
        # a catalogue statement of responsibility with several commas is not one "Family, Given" name:
        # keep it as a single literal name so that BibTeX importers do not truncate it
        if a.count(',')>1 or ' with ' in a or ' and ' in a.lower(): a='{'+a.replace('{','').replace('}','').rstrip('.')+'}'
        if a not in out: out.append(a)
    return out
AL={'aligned_high':'catalogue: aligned','aligned_ambiguous':'catalogue: ambiguous','ocr_only':'catalogue: not aligned (OCR only)'}
DG={'open_download':'access: open download','ia_borrow':'access: Internet Archive lending','none':'access: no digital copy found','hathi_search_only':'access: HathiTrust search only'}
WE={'Whole Earth Catalog','Whole Earth Review','CoEvolution Quarterly'}
def entry(r,n):
    L=[f"@book{{{key(r,n)},"]
    if names(r): L.append(f"  author = {{{' and '.join(a if a.startswith('{') else esc(a) for a in names(r))}}},")
    L.append(f"  title = {{{esc(r.get('canonical_title') or 'Untitled')}}},")
    for k,f in [('canonical_publisher','publisher'),('canonical_place','address')]:
        if r.get(k): L.append(f"  {f} = {{{esc(r[k])}}},")
    y=re.search(r'\d{4}',str(r.get('canonical_year') or ''))
    if y: L.append(f"  year = {{{y.group(0)}}},")
    for k in ('isbn','lccn'):
        v=r.get(k)
        if v: L.append(f"  {k} = {{{esc(v[0] if isinstance(v,list) else v)}}},")
    if str(r.get('url') or '').startswith('http'): L.append(f"  url = {{{r['url']}}},")
    tags=['reviewed in: '+p for p in r.get('periodicals',[])]+[AL.get(r.get('alignment_status'),''),DG.get(r.get('digitization_status'),'')]
    L.append(f"  keywords = {{{', '.join(esc(t) for t in tags if t)}}},")
    lines=[]
    for c in r.get('cited_in',[]):
        stem=c['document_id'].rsplit(':',1)[-1]; rv=', '.join(x for x in (c.get('reviewer') or []) if x)
        lines.append(f"{c.get('revue','')} {c.get('review_year') or ''}, {stem} p. {c.get('page_pdf')}"+(f", reviewed by {rv}" if rv else '')+(f": {url(stem,c.get('page_pdf'))}" if url(stem,c.get('page_pdf')) else ''))
    L.append("  note = {Reviews found by automatic extraction (EcoMedia, not audited). "+esc(' | '.join(lines)).replace('\\_','_').replace('\\#','#').replace('\\%','%').replace('\\&','&')+"},")
    L.append("}\n"); return '\n'.join(L)
rows=[json.loads(l) for l in (proj/'EcoMedia - bibliographie recensee/ecomedia_biblio_unifiee.jsonl').read_text().splitlines() if l.strip()]
sets={'ecomedia-reviewed-books-all.bib':rows,'ecomedia-reviewed-books-whole-earth.bib':[r for r in rows if set(r['periodicals'])&WE],'ecomedia-reviewed-books-whole-earth-aligned.bib':[r for r in rows if set(r['periodicals'])&WE and r['alignment_status']=='aligned_high']}
for f,R in sets.items():
    (out/f).write_text('\n'.join(entry(r,i+1) for i,r in enumerate(R)),encoding='utf-8'); print(f,len(R),round((out/f).stat().st_size/1e6,1),'Mo')
