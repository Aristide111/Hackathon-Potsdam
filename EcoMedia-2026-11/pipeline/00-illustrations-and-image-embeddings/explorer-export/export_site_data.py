"""Export a resumable Qwen index as static browser-readable shards and thumbnails."""
import argparse,json,sqlite3
from pathlib import Path
import numpy as np
from PIL import Image
p=argparse.ArgumentParser();p.add_argument('--corpus',type=Path,required=True);p.add_argument('--database',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--themes',type=Path,required=True);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True);(a.output/'thumbs').mkdir(exist_ok=True);(a.output/'vectors').mkdir(exist_ok=True)
meta=json.loads((a.corpus/'metadata_embedded.json').read_text());db=sqlite3.connect(a.database);ids={x[0] for x in db.execute('select id from vectors')};selected=[x for x in meta if x['output_image'] in ids];catalogue=[];shards=[]
for offset in range(0,len(selected),250):
 batch=selected[offset:offset+250];filename=f'vectors/{offset//250:04d}.f16';vectors=[]
 for row,x in enumerate(batch):
  blob=db.execute('select vector from vectors where id=?',(x['output_image'],)).fetchone()[0];v=np.frombuffer(blob,dtype='<f4');vectors.append(v);thumb='thumbs/'+x['output_image'].rsplit('.',1)[0]+'.webp';target=a.output/thumb
  if not target.exists():
   im=Image.open(a.corpus/'illustrations'/x['parent_folder'].replace('_','').lower()/x['output_image']).convert('RGB');im.thumbnail((480,480));im.save(target,format='WEBP',quality=78)
  catalogue.append({'id':x['output_image'],'periodical':x['periodical_title'],'year':x['year'],'issue':x.get('issue_number'),'page':x['page_number'],'caption':x.get('caption_text') or '', 'source':x['source_pdf'],'thumbnail':thumb,'shard':filename,'row':row})
 arr=np.asarray(vectors,dtype='<f2');arr.tofile(a.output/filename);shards.append({'file':filename,'count':len(batch),'bytes':arr.nbytes})
(a.output/'catalogue.json').write_text(json.dumps(catalogue,ensure_ascii=False,separators=(',',':')));(a.output/'themes.json').write_bytes(a.themes.read_bytes());(a.output/'manifest.json').write_text(json.dumps({'model':'qwen3-vl-embedding-8b','dimensions':4096,'dtype':'float16-le','total':len(meta),'encoded':len(selected),'complete':len(selected)==len(meta),'shards':shards},indent=2));print('Exported',len(selected),'of',len(meta))
