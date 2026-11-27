"""Draw the map (UMAP on 50 principal components of the BGE-M3 embeddings averaged per editorial unit)
and give an example of navigation by proximity and by distance. No API call."""
import sqlite3,json,sys,csv,collections,numpy as np,matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
O=sys.argv[1]; X=np.load('/tmp/X.npy'); Y=np.load('/tmp/Y.npy')
c=sqlite3.connect('/tmp/u.sqlite'); FAM={'WholeEarth_Catalog':'Whole Earth Catalog','Coevolution_Quarterly':'CoEvolution Quarterly','Wholeearth_Review':'Whole Earth Review'}
meta=collections.OrderedDict()
for r,doc,p,g,t,ex in c.execute("select row_idx,document_id,page_pdf,genre,title,extra_json from units order by row_idx"):
    per=doc.split(':')[1]
    if per in FAM: meta.setdefault(json.loads(ex)['unit_id'],(FAM[per],doc.split(':')[2],p,g or 'other',(t or '').replace('\n',' ')[:120]))
U=list(meta); assert len(U)==len(Y)
with open(f'{O}/donnees/carte_unites.csv','w',newline='') as f:
    w=csv.writer(f); w.writerow(['unit_id','periodical','issue','page_pdf','genre','title','x','y'])
    for u,(x,y) in zip(U,Y): w.writerow([u,*meta[u],round(float(x),4),round(float(y),4)])
G=np.array([meta[u][3] for u in U]); T=np.array([meta[u][0] for u in U])
gs=['review','article','advertisement','notice','letter','column','fiction','interview','poem','contents','editorial','other']
cm=plt.get_cmap('tab20')
fig,ax=plt.subplots(1,2,figsize=(15,7.2),dpi=200)
for i,g in enumerate(gs):
    m=G==g; ax[0].scatter(Y[m,0],Y[m,1],s=.6,alpha=.45,color=cm(i),label=f'{g} ({m.sum():,})',rasterized=True)
ax[0].set_title('Editorial units by genre'); 
for i,t in enumerate(FAM.values()):
    m=T==t; ax[1].scatter(Y[m,0],Y[m,1],s=.6,alpha=.4,color=['#d95f02','#1b9e77','#7570b3'][i],label=f'{t} ({m.sum():,})',rasterized=True)
ax[1].set_title('Editorial units by publication')
for a in ax: a.set_xticks([]); a.set_yticks([]); a.legend(markerscale=14,fontsize=8,loc='best',framealpha=.9)
fig.suptitle(f'Whole Earth family: {len(U):,} editorial units, BGE-M3 embeddings (unit mean), PCA 50 + UMAP',fontsize=11)
fig.tight_layout(); fig.savefig(f'{O}/figures/embedding-map-genre-and-title.png'); 
# voisinage / opposition
def find(s): return [i for i,u in enumerate(U) if s.lower() in meta[u][4].lower()]
out=[]
for q in ['Tools for Conviviality','Steps to an Ecology of Mind']:
    ii=find(q)
    if not ii: continue
    i=ii[0]; s=X@X[i]; o=np.argsort(s)
    out.append(f'## {meta[U[i]]}\nNearest:'); out+= [f'  {s[j]:.3f} {meta[U[j]]}' for j in o[::-1][1:9]]
    out.append('Farthest (long units only):'); far=[j for j in o if G[j] in('article','review','letter','fiction')][:8]; out+=[f'  {s[j]:.3f} {meta[U[j]]}' for j in far]
open(f'{O}/donnees/exemple_voisins_opposes.txt','w').write('\n'.join(out)); print('\n'.join(out))
# genre separation: share of the 10 nearest neighbours that have the same genre (sample)
rng=np.random.default_rng(0); S=rng.choice(len(U),3000,replace=False); sim=X[S]@X.T
nn=np.argsort(-sim,axis=1)[:,1:11]; same=(G[nn]==G[S][:,None]).mean()
base=sum((G==g).mean()**2 for g in set(G)); print('kNN same genre',round(float(same),3),'chance',round(float(base),3))
for g in ['review','article','advertisement','letter','poem','fiction']:
    m=G[S]==g; print(g, round(float((G[nn][m]==g).mean()),3))
