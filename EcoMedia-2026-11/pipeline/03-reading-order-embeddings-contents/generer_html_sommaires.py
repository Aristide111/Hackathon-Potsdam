"""Generate a structured, standalone offline HTML browser for all 490 EcoMedia tables of contents (grouped by printed sections + body editorial units)."""
import json
from pathlib import Path
import re
from statistics import median

GENRE_EN = {
    "article": "article",
    "compte_rendu": "review",
    "notice": "notice",
    "courrier": "letter",
    "lettre": "letter",
    "chronique": "column",
    "entretien": "interview",
    "editorial": "editorial",
    "fiction": "fiction",
    "poeme": "poem",
    "publicite": "advertisement",
    "sommaire": "contents",
    "autre": "other",
}


def detect_revue(stem: str) -> str:
    low = stem.lower()
    if "coevolutionquarterly" in low:
        return "CoEvolution Quarterly"
    if "wholeearthcatalog" in low:
        return "Whole Earth Catalog"
    if "wholeearthreview" in low:
        return "Whole Earth Review"
    if "lagueuleouverte" in low or "gueule" in low:
        return "La Gueule ouverte"
    if "wechselwirkung" in low or (stem[:4].isdigit() and stem.count("_") == 1 and stem[5:].isdigit()):
        return "Wechselwirkung"
    return "Other"


def load_jsonl(path: Path):
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            out.append(json.loads(line))
    return out


def main():
    som = Path(__file__).resolve().parent
    num_dir = som / "numeros"
    out_html = som / "Navigateur Sommaires EcoMedia.html"
    root_copy = som.parent / "EcoMedia - Sommaires du corpus.html"
    ssd_copy = Path("/path/to/release/EcoMedia-Dataset-2026-11-26/EcoMedia-TOC-Browser-2026-11-26.html")

    revues = []
    revue_idx = {}
    genres = []
    genre_idx = {}
    issues = []  # [revue_idx, stem, printed_toc_count, body_units_count, rel_pdf_path]
    toc_rows = []   # [issue_idx, section, folio, pdf_pages_str, titles_list, authors_str]
    body_rows = []  # [issue_idx, page_pdf, folio, genre_idx, title, authors_str, reviewed_str, continuation(0/1)]

    # Map stem -> relative path from project root (corpus/pdfs/<dir>/<file>.pdf)
    pdf_map = {}
    pdfs_root = som.parent / "corpus/pdfs"
    if pdfs_root.exists():
        for pdf in pdfs_root.glob("*/*.pdf"):
            pdf_map[pdf.stem] = f"corpus/pdfs/{pdf.parent.name}/{pdf.name}"

    for d in sorted(num_dir.iterdir()):
        if not d.is_dir():
            continue
        ufile = d / "unites.jsonl"
        sfile = d / "sommaire-candidats.jsonl"
        if not ufile.exists() and not sfile.exists():
            continue

        rev = detect_revue(d.name)
        if rev not in revue_idx:
            revue_idx[rev] = len(revues)
            revues.append(rev)

        idx = len(issues)
        folios = {}
        folio_to_pdf = {}
        offsets = []
        for frow in load_jsonl(d / "folios-candidats.jsonl"):
            pg = frow.get("page_pdf")
            fl = frow.get("folio")
            if pg is not None and fl is not None:
                fl_s = str(fl).strip()
                folios[pg] = fl_s
                m_fl = re.match(r"(\d+)", fl_s)
                if m_fl:
                    f_int = int(m_fl.group(1))
                    folio_to_pdf.setdefault(f_int, pg)
                    if 0 <= pg - f_int <= 20:
                        offsets.append(pg - f_int)
        med_offset = int(round(median(offsets))) if offsets else None

        # 1. Structured printed TOC rows (preserving sections/divisions + resolving PDF pages!)
        p_rows = load_jsonl(sfile)
        # Filter out noisy back-of-book index pages that match >30% of TOC entries
        cand_freq = {}
        for r in p_rows:
            for c in (r.get("page_candidates") or []):
                if c.get("page_pdf"):
                    cand_freq[int(c["page_pdf"])] = cand_freq.get(int(c["page_pdf"]), 0) + 1
        noisy_pages = {pg for pg, cnt in cand_freq.items() if len(p_rows) >= 6 and cnt > max(4, len(p_rows) * 0.30)}

        for r in p_rows:
            sec = (r.get("section") or "").strip() or "General / Unsectioned"
            folio = str(r.get("folio") or "").strip()
            titles = [str(t).strip() for t in (r.get("titles") or []) if t and str(t).strip()]
            authors = ", ".join(str(a).strip() for a in (r.get("authors_printed") or []) if a and str(a).strip())
            cands = [int(c["page_pdf"]) for c in (r.get("page_candidates") or []) if c.get("page_pdf") and int(c["page_pdf"]) not in noisy_pages]
            # Prefer exact folio->PDF resolution over noisy OCR title candidates
            resolved = None
            m_fl = re.match(r"(\d+)", folio)
            if m_fl:
                f_int = int(m_fl.group(1))
                resolved = folio_to_pdf.get(f_int)
                if resolved is None and med_offset is not None and f_int + med_offset >= 1:
                    resolved = f_int + med_offset
            final_pages = [resolved] if resolved else cands[:1]
            toc_rows.append([idx, sec, folio, ", ".join(str(x) for x in final_pages), titles, authors])

        # 2. Body editorial units (deduplicated/cleaned, genres in English)
        u_rows = load_jsonl(ufile)
        kept_body = 0
        for u in u_rows:
            raw_g = u.get("genre") or "other"
            g = GENRE_EN.get(raw_g, raw_g)
            if g not in genre_idx:
                genre_idx[g] = len(genres)
                genres.append(g)
            title = (u.get("title") or "").strip()
            authors = ", ".join(str(a).strip() for a in (u.get("authors") or []) if a and str(a).strip())
            reviewed = ", ".join(str(a).strip() for a in (u.get("reviewed_work_authors") or []) if a and str(a).strip())
            if not title and not authors and g in ("advertisement", "other"):
                continue
            pg = u.get("page_pdf") or 0
            cont = 1 if u.get("continuation") else 0
            body_rows.append([idx, pg, folios.get(pg, ""), genre_idx[g], title, authors, reviewed, cont])
            kept_body += 1

        issues.append([revue_idx[rev], d.name, len(p_rows), kept_body, pdf_map.get(d.name, "")])

    payload = json.dumps(
        {"revues": revues, "genres": genres, "issues": issues, "toc": toc_rows, "body": body_rows},
        ensure_ascii=False,
        separators=(",", ":"),
    ).replace("</", "<\\/")

    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>EcoMedia · Structured Tables of Contents (490 Issues)</title>
<style>
*{{box-sizing:border-box}}
body{{margin:0;background:#eef3ef;color:#172e25;font:14.5px/1.45 system-ui,-apple-system,sans-serif}}
header{{background:#153b32;color:#fff;padding:1.1rem 1.5rem}}
header h1{{margin:0;font-size:1.45rem}}
header p{{margin:.25rem 0 0;color:#cfe4da;font-size:.88rem}}
.bar{{position:sticky;top:0;z-index:10;background:#fff;border-bottom:1px solid #cbd9cf;padding:.65rem 1.5rem;display:flex;flex-wrap:wrap;gap:.55rem;align-items:center}}
select,input{{font:inherit;padding:.38rem .58rem;border:1px solid #b6c9be;border-radius:.35rem;background:#fff;color:#172e25}}
input[type=search]{{flex:1;min-width:220px}}
.tabs{{display:flex;gap:.35rem;margin-bottom:.8rem;align-items:center;flex-wrap:wrap}}
.tab{{border:1px solid #b6c9be;background:#fff;color:#172e25;padding:.38rem .75rem;border-radius:.35rem;cursor:pointer;font-size:.86rem;font-weight:500}}
.tab.active{{background:#153b32;color:#fff;border-color:#153b32}}
.stats{{font-size:.84rem;color:#3d544a;margin-left:auto}}
.layout{{display:grid;grid-template-columns:285px 1fr;min-height:calc(100vh - 122px)}}
aside{{background:#f7faf8;border-right:1px solid #d5e1d8;overflow-y:auto;max-height:calc(100vh - 122px);padding:.45rem}}
.issue-btn{{display:block;width:100%;text-align:left;border:0;background:transparent;padding:.38rem .5rem;border-radius:.3rem;cursor:pointer;font-size:.82rem;color:#1b382e}}
.issue-btn:hover{{background:#e4efe8}}
.issue-btn.active{{background:#153b32;color:#fff;font-weight:600}}
.issue-btn small{{opacity:.75;float:right}}
.pill{{display:inline-block;width:7px;height:7px;border-radius:50%;margin-right:5px;vertical-align:middle}}
.pill.has-toc{{background:#1c8a62}}
.pill.body-only{{background:#d4922a}}
main{{padding:1rem 1.4rem;overflow-y:auto;max-height:calc(100vh - 122px)}}
.sec-card{{background:#fff;border:1px solid #d5e1d8;border-radius:.45rem;margin-bottom:.85rem;overflow:hidden}}
.sec-head{{background:#e6f0ea;color:#143b31;padding:.5rem .8rem;font-weight:700;font-size:.94rem;display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #d5e1d8}}
.sec-head small{{font-weight:500;color:#415b50;font-size:.8rem}}
table{{width:100%;border-collapse:collapse;background:#fff}}
th,td{{text-align:left;padding:.4rem .6rem;border-bottom:1px solid #ebf1ec;vertical-align:top}}
th{{background:#f3f8f4;font-size:.8rem;color:#274a3e}}
tr:last-child td{{border-bottom:0}}
.tag{{display:inline-block;padding:.08rem .38rem;border-radius:.25rem;font-size:.75rem;background:#e3efe8;color:#14493b;white-space:nowrap}}
.cont{{background:#f3eee2;color:#7a5817;margin-left:.3rem}}
.subtitles{{margin:.18rem 0 0;padding-left:1.1rem;font-size:.84rem;color:#354c42}}
.muted{{color:#5a7066;font-size:.82rem}}
@media(max-width:820px){{.layout{{grid-template-columns:1fr}}aside{{max-height:220px}}}}
</style>
</head>
<body>
<header>
  <h1>EcoMedia · Structured Tables of Contents Browser</h1>
  <p id="subtitle">Loading…</p>
</header>
<div class="bar">
  <select id="revueSel"><option value="">All periodicals</option></select>
  <select id="genreSel"><option value="">All genres (Body view)</option></select>
  <input id="q" type="search" placeholder="Search section, title, author, reviewed author across all 490 issues…">
  <label class="muted" style="display:flex;align-items:center;gap:.3rem"><input type="checkbox" id="hideCont" checked> Hide continuations</label>
  <span class="stats" id="stats"></span>
</div>
<div class="layout">
  <aside id="issueList"></aside>
  <main>
    <div style="display:flex;justify-content:space-between;align-items:baseline;flex-wrap:wrap;gap:.5rem;margin-bottom:.5rem">
      <h2 id="viewTitle" style="margin:0;font-size:1.15rem"></h2>
      <span class="muted" id="issueMeta"></span>
    </div>
    <div class="tabs" id="tabs">
      <button class="tab active" id="tabToc">Structured TOC (by section)</button>
      <button class="tab" id="tabBody">Editorial Units (full body)</button>
    </div>
    <div id="content"></div>
  </main>
</div>
<script>
const DATA = {payload};
const {{revues, genres, issues, toc, body}} = DATA;

const tocByIssue = new Map();
for (const r of toc) {{
  if (!tocByIssue.has(r[0])) tocByIssue.set(r[0], []);
  tocByIssue.get(r[0]).push(r);
}}
const bodyByIssue = new Map();
for (const r of body) {{
  if (!bodyByIssue.has(r[0])) bodyByIssue.set(r[0], []);
  bodyByIssue.get(r[0]).push(r);
}}

const printedCount = issues.filter(i => i[2] > 0).length;
document.getElementById("subtitle").textContent =
  `${{issues.length}} issues (${{printedCount}} with structured printed sections · ${{issues.length - printedCount}} reconstructed from body) · ${{toc.length.toLocaleString()}} TOC rows · ${{body.length.toLocaleString()}} editorial units`;

const revueSel = document.getElementById("revueSel");
revues.forEach((rv, i) => {{
  const o = document.createElement("option");
  o.value = i; o.textContent = rv; revueSel.appendChild(o);
}});
const genreSel = document.getElementById("genreSel");
genres.slice().sort().forEach(g => {{
  const i = genres.indexOf(g);
  const o = document.createElement("option");
  o.value = i; o.textContent = g; genreSel.appendChild(o);
}});

let selectedIssue = 0;
let mode = "toc"; // "toc" or "body"

const issueList = document.getElementById("issueList");
const qInput = document.getElementById("q");
const hideCont = document.getElementById("hideCont");
const content = document.getElementById("content");
const viewTitle = document.getElementById("viewTitle");
const issueMeta = document.getElementById("issueMeta");
const stats = document.getElementById("stats");
const tabToc = document.getElementById("tabToc");
const tabBody = document.getElementById("tabBody");

function esc(s) {{
  return String(s ?? "").replace(/[&<>"]/g, c => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}}[c]));
}}

function pdfLink(issIdx, pageNum, label) {{
  const p = issues[issIdx] && issues[issIdx][4];
  const txt = esc(label ?? (pageNum ? `p.${{pageNum}}` : ""));
  if (!p || !pageNum) return txt;
  const href = encodeURI(p) + `#page=${{pageNum}}`;
  return `<a href="${{href}}" target="_blank" style="color:#12604b;font-weight:600;text-decoration:underline" title="Open PDF at page ${{pageNum}}">${{txt}}</a>`;
}}

function renderIssues() {{
  const rv = revueSel.value === "" ? -1 : Number(revueSel.value);
  issueList.innerHTML = "";
  let first = -1;
  issues.forEach((iss, idx) => {{
    if (rv !== -1 && iss[0] !== rv) return;
    if (first === -1) first = idx;
    const b = document.createElement("button");
    b.className = "issue-btn" + (idx === selectedIssue ? " active" : "");
    const dot = iss[2] > 0 ? '<span class="pill has-toc" title="Structured printed TOC"></span>' : '<span class="pill body-only" title="Reconstructed from body"></span>';
    b.innerHTML = `${{dot}}${{esc(iss[1])}}<small>${{iss[2] > 0 ? iss[2] + " · " : ""}}${{iss[3]}}</small>`;
    b.onclick = () => {{
      selectedIssue = idx;
      qInput.value = "";
      mode = iss[2] > 0 ? "toc" : "body";
      renderIssues();
      renderView();
    }};
    issueList.appendChild(b);
  }});
  if (rv !== -1 && (selectedIssue < 0 || issues[selectedIssue][0] !== rv)) {{
    selectedIssue = first;
    mode = issues[selectedIssue][2] > 0 ? "toc" : "body";
    renderIssues();
  }}
}}

function renderStructuredToc(issIdx) {{
  const rows = tocByIssue.get(issIdx) || [];
  if (!rows.length) {{
    return '<div class="sec-card"><div style="padding:1rem" class="muted">No printed table of contents in this issue — switch to <strong>Editorial Units (full body)</strong> to browse reconstructed contents.</div></div>';
  }}
  // Group by section preserving printed order
  const sections = [];
  const bySec = new Map();
  for (const r of rows) {{
    const sec = r[1];
    if (!bySec.has(sec)) {{
      const arr = [];
      bySec.set(sec, arr);
      sections.push([sec, arr]);
    }}
    bySec.get(sec).push(r);
  }}
  return sections.map(([sec, items]) => {{
    const trs = items.map(r => {{
      const titles = r[4] || [];
      let titleHtml = "";
      if (titles.length === 1) {{
        titleHtml = `<strong>${{esc(titles[0])}}</strong>`;
      }} else if (titles.length > 1) {{
        titleHtml = `<strong>${{esc(titles[0])}}</strong><ul class="subtitles">${{titles.slice(1).map(t => `<li>${{esc(t)}}</li>`).join("")}}</ul>`;
      }} else {{
        titleHtml = '<span class="muted">[section heading]</span>';
      }}
      const pdfLinks = (r[3] ? r[3].split(",").map(x => x.trim()).filter(Boolean).map(n => pdfLink(issIdx, Number(n), n)).join(", ") : "");
      return `<tr><td style="width:75px"><strong>${{esc(r[2])}}</strong></td><td style="width:85px" class="muted">${{pdfLinks}}</td><td>${{titleHtml}}</td><td style="width:26%">${{esc(r[5])}}</td></tr>`;
    }}).join("");
    return `<div class="sec-card"><div class="sec-head"><span>${{esc(sec)}}</span><small>${{items.length}} entries</small></div><table><thead><tr><th>Folio</th><th>PDF p.</th><th>Title(s)</th><th>Author(s)</th></tr></thead><tbody>${{trs}}</tbody></table></div>`;
  }}).join("");
}}

function renderBodyUnits(issIdx) {{
  const rows = bodyByIssue.get(issIdx) || [];
  const gn = genreSel.value === "" ? -1 : Number(genreSel.value);
  const skipCont = hideCont.checked;
  const filtered = rows.filter(r => (gn === -1 || r[3] === gn) && (!skipCont || r[7] === 0));
  if (!filtered.length) {{
    return '<div class="sec-card"><div style="padding:1rem" class="muted">No matching editorial units.</div></div>';
  }}
  const trs = filtered.map(r => {{
    const contBadge = r[7] ? '<span class="tag cont">cont.</span>' : "";
    return `<tr><td style="width:70px">${{pdfLink(issIdx, r[1], r[1])}}</td><td style="width:65px" class="muted">${{esc(r[2])}}</td><td style="width:115px"><span class="tag">${{esc(genres[r[3]])}}</span>${{contBadge}}</td><td>${{esc(r[4] || "[untitled]")}}</td><td style="width:20%">${{esc(r[5])}}</td><td style="width:18%">${{esc(r[6])}}</td></tr>`;
  }}).join("");
  return `<div class="sec-card"><table><thead><tr><th>PDF p.</th><th>Folio</th><th>Genre</th><th>Title</th><th>Author(s)</th><th>Reviewed</th></tr></thead><tbody>${{trs}}</tbody></table></div>`;
}}

function renderSearch(q) {{
  const rv = revueSel.value === "" ? -1 : Number(revueSel.value);
  const gn = genreSel.value === "" ? -1 : Number(genreSel.value);
  const skipCont = hideCont.checked;
  const out = [];
  let total = 0;
  const limit = 250;

  // Search printed TOC first if no genre filter
  if (gn === -1) {{
    for (const r of toc) {{
      const iss = issues[r[0]];
      if (rv !== -1 && iss[0] !== rv) continue;
      const hay = (r[1] + " " + (r[4] || []).join(" ") + " " + r[5] + " " + iss[1]).toLowerCase();
      if (!hay.includes(q)) continue;
      total++;
      if (out.length < limit) {{
        const firstPg = r[3] ? Number(r[3].split(",")[0].trim()) : 0;
        const refCell = firstPg ? pdfLink(r[0], firstPg, r[2] || `p.${{firstPg}}`) : esc(r[2]);
        out.push(`<tr><td>${{refCell}}</td><td><span class="tag">TOC · ${{esc(r[1])}}</span></td><td><div class="muted">${{esc(iss[1])}}</div><strong>${{esc((r[4] || []).join(" · "))}}</strong></td><td>${{esc(r[5])}}</td><td></td></tr>`);
      }}
    }}
  }}
  // Search body units
  for (const r of body) {{
    const iss = issues[r[0]];
    if (rv !== -1 && iss[0] !== rv) continue;
    if (gn !== -1 && r[3] !== gn) continue;
    if (skipCont && r[7] === 1) continue;
    const hay = (r[4] + " " + r[5] + " " + r[6] + " " + iss[1]).toLowerCase();
    if (!hay.includes(q)) continue;
    total++;
    if (out.length < limit) {{
      out.push(`<tr><td>${{pdfLink(r[0], r[1], "p." + r[1])}}</td><td><span class="tag">${{esc(genres[r[3]])}}</span></td><td><div class="muted">${{esc(iss[1])}}</div>${{esc(r[4] || "[untitled]")}}</td><td>${{esc(r[5])}}</td><td>${{esc(r[6])}}</td></tr>`);
    }}
  }}
  stats.textContent = `${{total.toLocaleString()}} matches` + (total > limit ? ` (first ${{limit}})` : "");
  viewTitle.textContent = `Search results for “${{qInput.value.trim()}}”`;
  issueMeta.textContent = "";
  document.getElementById("tabs").style.display = "none";
  content.innerHTML = `<div class="sec-card"><table><thead><tr><th style="width:70px">Ref</th><th style="width:150px">Section / Genre</th><th>Title</th><th style="width:20%">Author(s)</th><th style="width:16%">Reviewed</th></tr></thead><tbody>${{out.join("") || '<tr><td colspan="5" class="muted">No matches.</td></tr>'}}</tbody></table></div>`;
}}

function renderView() {{
  const q = qInput.value.trim().toLowerCase();
  if (q) {{
    renderSearch(q);
    return;
  }}
  document.getElementById("tabs").style.display = "flex";
  const iss = issues[selectedIssue];
  viewTitle.textContent = `${{revues[iss[0]]}} · ${{iss[1]}}`;
  issueMeta.textContent = `${{iss[2]}} printed TOC entries · ${{iss[3]}} body units`;
  tabToc.className = "tab" + (mode === "toc" ? " active" : "");
  tabBody.className = "tab" + (mode === "body" ? " active" : "");
  tabToc.textContent = `Structured TOC by section (${{iss[2]}})`;
  tabBody.textContent = `Editorial Units from body (${{iss[3]}})`;
  stats.textContent = "";
  content.innerHTML = mode === "toc" ? renderStructuredToc(selectedIssue) : renderBodyUnits(selectedIssue);
}}

tabToc.onclick = () => {{ mode = "toc"; renderView(); }};
tabBody.onclick = () => {{ mode = "body"; renderView(); }};
revueSel.onchange = () => {{ renderIssues(); renderView(); }};
genreSel.onchange = () => {{ if (genreSel.value !== "") mode = "body"; renderView(); }};
hideCont.onchange = () => renderView();
let timer = null;
qInput.oninput = () => {{ clearTimeout(timer); timer = setTimeout(renderView, 150); }};

renderIssues();
renderView();
</script>
</body>
</html>
"""
    out_html.write_text(html, encoding="utf-8")
    root_copy.write_text(html, encoding="utf-8")
    if ssd_copy.parent.exists():
        ssd_copy.write_text(html, encoding="utf-8")
    print(f"HTML structuré généré : {out_html.stat().st_size / 1024 / 1024:.2f} Mio | {len(issues)} numéros | {len(toc_rows)} entrées sommaire structuré | {len(body_rows)} unités corps")


if __name__ == "__main__":
    main()
