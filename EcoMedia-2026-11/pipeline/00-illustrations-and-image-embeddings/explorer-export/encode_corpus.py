"""Encode a complete image corpus with Albert; SQLite checkpoints permit safe resume."""
import argparse,base64,concurrent.futures,io,json,os,sqlite3,time,urllib.request,urllib.error
from pathlib import Path
import threading
import numpy as np
from PIL import Image
MODEL='qwen3-vl-embedding-8b'
class DailyQuotaReached(RuntimeError):pass
def main():
 p=argparse.ArgumentParser();p.add_argument('--corpus',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--workers',type=int,default=1);p.add_argument('--interval',type=float,default=1.5);p.add_argument('--seed-test',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
 data=json.loads((a.corpus/'metadata_embedded.json').read_text());db=sqlite3.connect(a.output/'embeddings.sqlite');db.execute('CREATE TABLE IF NOT EXISTS vectors (id TEXT PRIMARY KEY, model TEXT, vector BLOB, seconds REAL)');db.execute('CREATE TABLE IF NOT EXISTS failures (id TEXT PRIMARY KEY, error TEXT)');db.commit()
 if a.seed_test and (a.seed_test/'results.json').exists():
  old=json.loads((a.seed_test/'results.json').read_text())
  for i,item in enumerate(old['sample']):
   cache=a.seed_test/f'image-{i:02d}.json'
   if cache.exists():
    c=json.loads(cache.read_text());v=np.array(c['v'],dtype='<f4');db.execute('INSERT OR IGNORE INTO vectors VALUES (?,?,?,?)',(item['file'],MODEL,v.tobytes(),c['sec']))
  db.commit()
 done={r[0] for r in db.execute('SELECT id FROM vectors WHERE model=?',(MODEL,))};todo=[x for x in data if x['output_image'] not in done];start=time.time();initial=len(done)
 lock=threading.Lock();last=[0.0]
 def encode(x):
  path=a.corpus/'illustrations'/x['parent_folder'].replace('_','').lower()/x['output_image'];im=Image.open(path).convert('RGB');im.thumbnail((640,640));buf=io.BytesIO();im.save(buf,format='JPEG');url='data:image/jpeg;base64,'+base64.b64encode(buf.getvalue()).decode()
  payload=json.dumps({'model':MODEL,'messages':[{'role':'user','content':[{'type':'image_url','image_url':{'url':url}}]}]}).encode();t=time.time()
  for attempt in range(5):
   try:
    with lock:
     time.sleep(max(0,a.interval-(time.monotonic()-last[0])));last[0]=time.monotonic()
    req=urllib.request.Request('https://albert.api.etalab.gouv.fr/v1/embeddings',data=payload,headers={'Authorization':'Bearer '+os.environ['ALBERT_API_KEY'],'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=90) as f:r=json.load(f)
    v=np.asarray(r['data'][0]['embedding'],dtype='<f4');norm=np.linalg.norm(v)
    if v.shape!=(4096,) or not np.isfinite(v).all() or norm==0:raise ValueError('Invalid vector shape or values')
    return x['output_image'],(v/norm).tobytes(),time.time()-t,None
   except urllib.error.HTTPError as e:
    error=f'HTTP {e.code}'
    if e.code==429 and 'per day' in e.read().decode(errors='replace').lower():raise DailyQuotaReached('Albert daily request quota reached; resume after quota renewal')
    if e.code not in [429,500,502,503,504]:return x['output_image'],None,0,error
    time.sleep(max(2**attempt,float(e.headers.get('x-ratelimit-reset-requests','30s').rstrip('s')) if e.code==429 else 2))
   except DailyQuotaReached:raise
   except Exception as e:
    error=type(e).__name__+': '+str(e)[:120];time.sleep(min(20,2**attempt))
  return x['output_image'],None,0,error
 def status():
  n=db.execute('SELECT count(*) FROM vectors').fetchone()[0];elapsed=time.time()-start;speed=(n-initial)/elapsed if elapsed else 0;s={'model':MODEL,'total':len(data),'encoded':n,'failed':db.execute('SELECT count(*) FROM failures').fetchone()[0],'elapsed_seconds':round(elapsed),'images_per_second':round(speed,3),'eta_seconds':round((len(data)-n)/speed) if speed else None};(a.output/'progress.json').write_text(json.dumps(s,indent=2));print(json.dumps(s),flush=True)
 status()
 # Bounded batches avoid queueing thousands of image objects or requests.
 with concurrent.futures.ThreadPoolExecutor(max_workers=a.workers) as pool:
  for offset in range(0,len(todo),100):
   for name,blob,sec,error in pool.map(encode,todo[offset:offset+100]):
    if error:db.execute('INSERT OR REPLACE INTO failures VALUES (?,?)',(name,error))
    else:db.execute('INSERT OR REPLACE INTO vectors VALUES (?,?,?,?)',(name,MODEL,blob,sec));db.execute('DELETE FROM failures WHERE id=?',(name,))
    db.commit()
    if db.execute('SELECT count(*) FROM vectors').fetchone()[0]%10==0:status()
   status()
 db.close()
if __name__=='__main__':main()
