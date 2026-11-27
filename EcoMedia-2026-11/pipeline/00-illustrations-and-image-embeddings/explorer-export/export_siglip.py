from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import numpy as np
from PIL import Image

base = Path('/path/to/ecomedia/image_vector/siglip')
root = Path(__file__).resolve().parents[1]
out = root / 'docs/assets/data'
out.mkdir(parents=True, exist_ok=True)
(out / 'thumbs').mkdir(exist_ok=True)
(out / 'vectors').mkdir(exist_ok=True)

meta = json.loads((base / 'metadata_embedded.json').read_text())
vectors = np.load(base / 'embeddings_image.npy', mmap_mode='r')
selected = list(enumerate(meta))
catalogue = []
shards = []
missing_thumbs = []

sources_online_path = out / 'sources_online.json'
sources_online = json.loads(sources_online_path.read_text()) if sources_online_path.exists() else {}
archive_ids = sources_online.get('archive_org', {})
wsw_map = sources_online.get('wechselwirkung_eperiodica', {})


def resolve_online_url(source_pdf: str, page: int) -> str:
    page = max(1, int(page or 1))
    if source_pdf in archive_ids:
        ident = archive_ids[source_pdf]
        return f'https://archive.org/details/{ident}/page/n{page - 1}/mode/1up'
    if '_LaGueuleOuverte_' in source_pdf:
        issue = int(source_pdf.split('_LaGueuleOuverte_')[1].split('.')[0])
        return f'https://archivesautonomies.org/IMG/pdf/ecologieradicale/lagueuleouverte/lagueuleouverte-n{issue:03d}.pdf#page={page}'
    if source_pdf in wsw_map:
        info = wsw_map[source_pdf]
        target_page = int(info['start_page']) + page - 1
        return f"https://www.e-periodica.ch/digbib/view?pid=wsw-001:{info['year']}:{info['band']}::{target_page}"
    return ''


for offset in range(0, len(selected), 250):
    batch = selected[offset : offset + 250]
    name = f'vectors/{offset // 250:04d}.f16'
    a = np.stack([vectors[i] for i, _ in batch]).astype('float32')
    norms = np.linalg.norm(a, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    a /= norms
    a.astype('<f2').tofile(out / name)
    shards.append({'file': name, 'count': len(batch), 'bytes': len(batch) * 768 * 2})
    for row, (i, x) in enumerate(batch):
        thumb = 'thumbs/' + x['output_image'].rsplit('.', 1)[0] + '.webp'
        p = out / thumb
        if not p.exists():
            src = base / 'illustrations' / x['parent_folder'].replace('_', '').lower() / x['output_image']
            missing_thumbs.append((src, p))
        catalogue.append({
            'id': x['output_image'],
            'periodical': x['periodical_title'],
            'year': x['year'],
            'issue': x.get('issue_number'),
            'page': x['page_number'],
            'caption': x.get('caption_text') or '',
            'source': x['source_pdf'],
            'source_url': resolve_online_url(x['source_pdf'], x['page_number']),
            'thumbnail': thumb,
            'shard': name,
            'row': row,
        })

print(f'Vectors exported: {len(catalogue)} images in {len(shards)} shards. Missing thumbs to generate: {len(missing_thumbs)}', flush=True)

def make_thumb(item):
    src, dst = item
    with Image.open(src) as im:
        im = im.convert('RGB')
        im.thumbnail((360, 360))
        im.save(dst, format='WEBP', quality=75)

if missing_thumbs:
    workers = min(16, (os.cpu_count() or 4) * 2)
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for idx, _ in enumerate(ex.map(make_thumb, missing_thumbs), 1):
            if idx % 2500 == 0 or idx == len(missing_thumbs):
                print(f'Thumbnails: {idx}/{len(missing_thumbs)}', flush=True)

(out / 'catalogue.json').write_text(json.dumps(catalogue, ensure_ascii=False, separators=(',', ':')))
(out / 'manifest.json').write_text(
    json.dumps(
        {
            'model': 'google/siglip2-base-patch16-224',
            'dimensions': 768,
            'dtype': 'float16-le',
            'total': len(selected),
            'encoded': len(selected),
            'complete': True,
            'shards': shards,
        },
        indent=2,
    )
)
themes = [
    {'label': l, 'query': q}
    for l, q in [
        ('Nuclear power', 'nuclear power plant'),
        ('Forests', 'a tree in a forest'),
        ('Landscapes', 'a photograph of a landscape'),
        ('Agriculture', 'a tractor in a field'),
        ('Alternative energy', 'solar panels and wind turbines'),
        ('Wildlife', 'wild animals and birds'),
        ('Pollution', 'a factory emitting smoke'),
        ('Activism', 'an environmental protest with banners'),
    ]
]
(out / 'themes.json').write_text(json.dumps(themes, ensure_ascii=False))
print('EXPORT_SIGLIP_DONE', flush=True)
