"""Map of the editorial units of the Whole Earth family (WEC, CQ, WER) from the existing
BGE-M3 embeddings (units_all). Mean of the chunks of each unit, then 2D UMAP.
No API call. Outputs: the unit matrix used by carte_umap.py and carte_figures.py."""
import sqlite3,json,sys,os,numpy as np,collections
src=sys.argv[1]; out=sys.argv[2]
c=sqlite3.connect('/tmp/u.sqlite')
rows=c.execute("select row_idx,document_id,page_pdf,genre,title,extra_json from units").fetchall()
V=np.memmap(os.path.join(src,'units_all_vectors.f32'),dtype='<f4',mode='r').reshape(-1,1024)
FAM={'WholeEarth_Catalog':'Whole Earth Catalog','Coevolution_Quarterly':'CoEvolution Quarterly','Wholeearth_Review':'Whole Earth Review'}
idx=collections.OrderedDict(); meta={}
for r,doc,p,g,t,ex in rows:
    per=doc.split(':')[1]
    if per not in FAM: continue
    u=json.loads(ex)['unit_id']; idx.setdefault(u,[]).append(r)
    meta.setdefault(u,(FAM[per],doc.split(':')[2],p,g or 'other',(t or '').replace('\n',' ')[:120]))
U=list(idx); X=np.zeros((len(U),1024),dtype='float32')
for i,u in enumerate(U):
    v=np.asarray(V[idx[u]]).mean(0); X[i]=v/np.linalg.norm(v)
np.save('/tmp/X.npy',X); print(len(U),'unites',flush=True)
import umap
Y=umap.UMAP(n_neighbors=30,min_dist=0.1,metric='cosine',random_state=42,low_memory=True).fit_transform(X)
import csv
with open(os.path.join(out,'donnees','carte_unites.csv'),'w',newline='') as f:
    w=csv.writer(f); w.writerow(['unit_id','periodical','issue','page_pdf','genre','title','x','y'])
    for u,(x,y) in zip(U,Y): w.writerow([u,*meta[u],round(float(x),4),round(float(y),4)])
print('fini',flush=True)
