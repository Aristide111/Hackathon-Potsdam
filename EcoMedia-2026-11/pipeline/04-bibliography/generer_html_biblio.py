"""Generate the fast, standalone offline HTML Bibliography Browser from the unified deduplicated 5-periodical catalog (ecomedia_biblio_unifiee.jsonl)."""
import json
from pathlib import Path

REVUES = [
    "CoEvolution Quarterly",
    "Wechselwirkung",
    "La Gueule ouverte",
    "Whole Earth Review",
    "Whole Earth Catalog",
]


def build_html(proj: Path, ssd_mode: bool = False) -> tuple[str, int]:
    bib_dir = proj / "EcoMedia - bibliographie recensee"
    uni_path = bib_dir / "ecomedia_biblio_unifiee.jsonl"

    pdf_map = {}
    pdfs_root = proj / "corpus/pdfs"
    if pdfs_root.exists():
        for pdf in pdfs_root.glob("*/*.pdf"):
            pdf_map[pdf.stem] = f"corpus/pdfs/{pdf.parent.name}/{pdf.name}"

    book_prefix = "06-bibliographies-and-books/books-pdf/" if ssd_mode else "EcoMedia - bibliographie recensee/Livres-PDF/"
    rev_to_idx = {r: i for i, r in enumerate(REVUES)}

    # Compact rows:
    # [rev_indices_list, title, authors_str, year_str, publisher, align_status, dig_status, url, local_pdf_rel, cites_list]
    rows = []
    for line in uni_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        w = json.loads(line)
        r_idxs = [rev_to_idx[r] for r in (w.get("periodicals") or []) if r in rev_to_idx]
        local_fn = w.get("local_pdf") or ""
        local_rel = (book_prefix + local_fn) if local_fn else ""
        cites = []
        for c in (w.get("cited_in") or [])[:12]:
            doc_id = c.get("document_id") or ""
            stem = doc_id.rsplit(":", 1)[-1]
            pg = c.get("page_pdf") or 0
            rev_by = ", ".join(str(a) for a in (c.get("reviewer") or []) if a)
            cites.append([stem, pg, pdf_map.get(stem, ""), rev_by])
        authors = "; ".join(str(a) for a in (w.get("canonical_authors") or []) if a)
        rows.append([
            r_idxs,
            w.get("canonical_title") or "Untitled",
            authors,
            str(w.get("canonical_year") or ""),
            str(w.get("canonical_publisher") or ""),
            w.get("alignment_status") or "ocr_only",
            w.get("digitization_status") or "none",
            w.get("url") or "",
            local_rel,
            cites,
        ])

    payload = json.dumps(
        {"revues": REVUES, "rows": rows},
        ensure_ascii=False,
        separators=(",", ":"),
    ).replace("</", "<\\/")

    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>EcoMedia · Unified Reviewed Books Bibliography (Deduplicated)</title>
<style>
*{{box-sizing:border-box}}
body{{margin:0;background:#eef3ef;color:#172e25;font:14px/1.45 system-ui,-apple-system,sans-serif}}
header{{background:#14382f;color:#fff;padding:1.1rem 1.5rem}}
header h1{{margin:0;font-size:1.45rem}}
header p{{margin:.25rem 0 0;color:#cfe4da;font-size:.88rem}}
.bar{{position:sticky;top:0;z-index:10;background:#fff;border-bottom:1px solid #cbd9cf;padding:.65rem 1.5rem;display:flex;flex-wrap:wrap;gap:.5rem;align-items:center}}
select,input,button{{font:inherit;padding:.38rem .58rem;border:1px solid #b6c9be;border-radius:.35rem;background:#fff;color:#172e25}}
input[type=search]{{flex:1;min-width:220px}}
button.primary{{background:#145c49;color:#fff;border-color:#145c49;cursor:pointer;font-weight:600}}
button.primary:hover{{background:#0f4738}}
.stats{{font-size:.84rem;color:#3d544a;margin-left:auto}}
main{{max-width:1380px;margin:auto;padding:.9rem 1.2rem}}
table{{width:100%;border-collapse:collapse;background:#fff;border:1px solid #d5e1d8;border-radius:.45rem;overflow:hidden}}
th,td{{text-align:left;padding:.42rem .55rem;border-bottom:1px solid #e7efe9;vertical-align:top}}
th{{background:#edf4ee;font-size:.82rem;color:#1b3e33}}
tr:last-child td{{border-bottom:0}}
.tag{{display:inline-block;padding:.08rem .38rem;border-radius:.25rem;font-size:.73rem;font-weight:600;white-space:nowrap;margin:.08rem .2rem .08rem 0}}
.ok{{background:#d9f2e5;color:#0e5739}}.amb{{background:#fef1d6;color:#7a4f01}}.ocr{{background:#eef1ef;color:#4a5c53}}
.rev{{background:#e6f0ea;color:#143b31}}
.pdf-btn{{display:inline-block;background:#145c49;color:#fff;padding:.1rem .4rem;border-radius:.25rem;text-decoration:none;font-size:.75rem;font-weight:600;margin-right:.3rem}}
.ext-btn{{display:inline-block;background:#e4efe8;color:#14493b;padding:.1rem .4rem;border-radius:.25rem;text-decoration:none;font-size:.75rem;font-weight:600}}
.cite{{display:inline-block;margin:.1rem .25rem .1rem 0;font-size:.78rem;color:#145c49}}
.muted{{color:#5a7066;font-size:.8rem}}
.pager{{display:flex;gap:.5rem;align-items:center;justify-content:center;margin:.9rem 0}}
.pager button{{cursor:pointer}}
</style>
</head>
<body>
<header>
  <h1>EcoMedia · Unified Reviewed Books Bibliography</h1>
  <p id="subtitle">Loading…</p>
</header>
<div class="bar">
  <select id="revSel">
    <option value="">All 5 periodicals</option>
    <option value="multi">Reviewed in 2+ periodicals</option>
  </select>
  <select id="alSel">
    <option value="">All alignment</option>
    <option value="aligned_high">High confidence</option>
    <option value="aligned_ambiguous">Ambiguous</option>
    <option value="ocr_only">OCR only</option>
  </select>
  <select id="digSel">
    <option value="">All digitization</option>
    <option value="local_pdf">Has local PDF (Livres-PDF/)</option>
    <option value="open_download">Open download</option>
    <option value="ia_borrow">Internet Archive borrow</option>
    <option value="none">No digitization</option>
  </select>
  <select id="sortSel">
    <option value="cites">Sort: Most reviewed</option>
    <option value="year_asc">Sort: Year (oldest)</option>
    <option value="year_desc">Sort: Year (newest)</option>
    <option value="author">Sort: Author (A–Z)</option>
    <option value="title">Sort: Title (A–Z)</option>
  </select>
  <input id="q" type="search" placeholder="Search title, author, publisher, year, reviewer…">
  <button class="primary" id="exportBib" title="Download current filtered selection as BibTeX">Export BibTeX</button>
  <span class="stats" id="stats"></span>
</div>
<main>
  <table>
    <thead>
      <tr>
        <th style="width:15%">Periodical(s)</th>
        <th style="width:24%">Title &amp; Publisher</th>
        <th style="width:16%">Author(s)</th>
        <th style="width:52px">Year</th>
        <th style="width:95px">Status</th>
        <th style="width:130px">Access</th>
        <th>Reviewed in (deduplicated per page · click to open PDF)</th>
      </tr>
    </thead>
    <tbody id="tbody"></tbody>
  </table>
  <div class="pager">
    <button id="prevBtn">← Previous</button>
    <span id="pageInfo" class="muted"></span>
    <button id="nextBtn">Next →</button>
  </div>
</main>
<script>
const DATA = {payload};
const {{revues, rows}} = DATA;
const PAGE_SIZE = 100;
let filtered = rows;
let page = 0;

const revSel = document.getElementById("revSel");
revues.forEach((r, i) => {{
  const o = document.createElement("option");
  o.value = String(i); o.textContent = r; revSel.appendChild(o);
}});
const alSel = document.getElementById("alSel");
const digSel = document.getElementById("digSel");
const sortSel = document.getElementById("sortSel");
const qInput = document.getElementById("q");
const tbody = document.getElementById("tbody");
const stats = document.getElementById("stats");
const pageInfo = document.getElementById("pageInfo");

const localCount = rows.filter(r => r[8]).length;
const multiCount = rows.filter(r => r[0].length >= 2).length;
document.getElementById("subtitle").textContent =
  `${{rows.length.toLocaleString()}} deduplicated unique books across ${{revues.length}} periodicals · ${{multiCount.toLocaleString()}} reviewed in 2+ periodicals · ${{localCount}} local PDFs linked`;

function esc(s) {{
  return String(s ?? "").replace(/[&<>"]/g, c => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}}[c]));
}}

function applyFilters() {{
  const rv = revSel.value;
  const al = alSel.value;
  const dig = digSel.value;
  const q = qInput.value.trim().toLowerCase();

  filtered = rows.filter(r => {{
    if (rv === "multi" && r[0].length < 2) return false;
    if (rv !== "" && rv !== "multi" && !r[0].includes(Number(rv))) return false;
    if (al && r[5] !== al) return false;
    if (dig === "local_pdf" && !r[8]) return false;
    if (dig && dig !== "local_pdf" && r[6] !== dig) return false;
    if (q) {{
      const citeText = r[9].map(c => c[0] + " " + c[3]).join(" ");
      const hay = (r[1] + " " + r[2] + " " + r[3] + " " + r[4] + " " + citeText).toLowerCase();
      if (!hay.includes(q)) return false;
    }}
    return true;
  }});

  const s = sortSel.value;
  if (s === "cites") filtered.sort((a, b) => b[9].length - a[9].length || b[0].length - a[0].length || a[1].localeCompare(b[1]));
  else if (s === "year_asc") filtered.sort((a, b) => (Number(a[3]) || 9999) - (Number(b[3]) || 9999));
  else if (s === "year_desc") filtered.sort((a, b) => (Number(b[3]) || 0) - (Number(a[3]) || 0));
  else if (s === "author") filtered.sort((a, b) => (a[2] || "zzz").localeCompare(b[2] || "zzz"));
  else if (s === "title") filtered.sort((a, b) => a[1].localeCompare(b[1]));

  page = 0;
  render();
}}

function render() {{
  const start = page * PAGE_SIZE;
  const slice = filtered.slice(start, start + PAGE_SIZE);
  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  stats.textContent = `${{filtered.length.toLocaleString()}} unique books`;
  pageInfo.textContent = `Page ${{page + 1}} / ${{totalPages}}`;
  document.getElementById("prevBtn").disabled = page === 0;
  document.getElementById("nextBtn").disabled = page + 1 >= totalPages;

  tbody.innerHTML = slice.map(r => {{
    const revsHtml = r[0].map(i => `<span class="tag rev">${{esc(revues[i])}}</span>`).join("");
    const alCls = r[5] === "aligned_high" ? "ok" : (r[5] === "aligned_ambiguous" ? "amb" : "ocr");
    const alLbl = r[5] === "aligned_high" ? "aligned" : (r[5] === "aligned_ambiguous" ? "ambiguous" : "ocr only");
    let access = "";
    if (r[8]) access += `<a class="pdf-btn" href="${{encodeURI(r[8])}}" target="_blank">Local PDF</a>`;
    if (r[7]) access += `<a class="ext-btn" href="${{esc(r[7])}}" target="_blank">${{r[6] === "open_download" ? "Open IA/HT" : (r[6] === "ia_borrow" ? "IA Borrow" : "Catalog")}}</a>`;
    const citesHtml = r[9].map(c => {{
      const lbl = `${{c[0]}} p.${{c[1]}}` + (c[3] ? ` (${{c[3]}})` : "");
      if (c[2] && c[1]) {{
        return `<a class="cite" href="${{encodeURI(c[2])}}#page=${{c[1]}}" target="_blank">${{esc(lbl)}}</a>`;
      }}
      return `<span class="cite">${{esc(lbl)}}</span>`;
    }}).join(" ");
    const pub = r[4] ? `<div class="muted">${{esc(r[4])}}</div>` : "";
    return `<tr><td>${{revsHtml}}</td><td><strong>${{esc(r[1])}}</strong>${{pub}}</td><td>${{esc(r[2])}}</td><td>${{esc(r[3])}}</td><td><span class="tag ${{alCls}}">${{alLbl}}</span></td><td>${{access || '<span class="muted">—</span>'}}</td><td>${{citesHtml}}</td></tr>`;
  }}).join("") || '<tr><td colspan="7" class="muted">No matching books.</td></tr>';
}}

document.getElementById("prevBtn").onclick = () => {{ if (page > 0) {{ page--; render(); window.scrollTo(0, 0); }} }};
document.getElementById("nextBtn").onclick = () => {{ if ((page + 1) * PAGE_SIZE < filtered.length) {{ page++; render(); window.scrollTo(0, 0); }} }};
[revSel, alSel, digSel, sortSel].forEach(el => el.onchange = applyFilters);
let timer = null;
qInput.oninput = () => {{ clearTimeout(timer); timer = setTimeout(applyFilters, 180); }};

document.getElementById("exportBib").onclick = () => {{
  const lines = filtered.map((r, i) => {{
    const key = `ecomedia_${{i + 1}}`;
    const f = [];
    if (r[2]) f.push(`  author = {{${{r[2].replace(/;/g, " and")}}}}`);
    f.push(`  title = {{${{r[1]}}}}`);
    if (r[4]) f.push(`  publisher = {{${{r[4]}}}}`);
    if (r[3]) f.push(`  year = {{${{r[3]}}}}`);
    if (r[7]) f.push(`  url = {{${{r[7]}}}}`);
    f.push(`  note = {{Reviewed in ${{r[0].map(idx => revues[idx]).join(", ")}}}}`);
    return `@book{{${{key}},\\n${{f.join(",\\n")}}\\n}}`;
  }});
  const blob = new Blob([lines.join("\\n\\n") + "\\n"], {{type: "text/plain;charset=utf-8"}});
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "ecomedia-unified-bibliography.bib";
  a.click();
}};

applyFilters();
</script>
</body>
</html>
"""
    return html, len(rows)


def main():
    proj = Path("/path/to/ecomedia")
    html_mac, n = build_html(proj, ssd_mode=False)
    out_mac = proj / "EcoMedia - Bibliographie recensee.html"
    out_mac.write_text(html_mac, encoding="utf-8")
    print(f"Mac HTML OK : {out_mac} ({out_mac.stat().st_size / 1024 / 1024:.2f} MiB, {n} livres unifiés)")

    ssd_dir = Path("/path/to/release/EcoMedia-Dataset-2026-11-26")
    if ssd_dir.exists():
        html_ssd, _ = build_html(proj, ssd_mode=True)
        out_ssd = ssd_dir / "EcoMedia-Bibliography-Browser-2026-11-26.html"
        out_ssd.write_text(html_ssd, encoding="utf-8")
        print(f"SSD HTML OK : {out_ssd} ({out_ssd.stat().st_size / 1024 / 1024:.2f} MiB)")


if __name__ == "__main__":
    main()
