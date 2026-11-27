"""Tests of navigation "by opposition", restricted to the book reviews of the Whole Earth family.
Three definitions compared: (a) lowest raw cosine; (b) most negative cosine after centring on the
mean of the reviews; (c) the same after removing the first 5 principal components
(which mostly carry register and format). No API call."""
import sqlite3,json,collections,numpy as np,sys
X=np.load('/tmp/X.npy'); c=sqlite3.connect('/tmp/u.sqlite'); FAM={'WholeEarth_Catalog':'WEC','Coevolution_Quarterly':'CQ','Wholeearth_Review':'WER'}
meta=collections.OrderedDict()
for r,doc,p,g,t,ex,tx in c.execute("select row_idx,document_id,page_pdf,genre,title,extra_json,text from units order by row_idx"):
    per=doc.split(':')[1]
    if per in FAM:
        u=json.loads(ex)['unit_id']
        if u not in meta: meta[u]=[FAM[per],doc.split(':')[2],p,g or 'other',(t or '').replace('\n',' ')[:60],len(tx.split())]
        else: meta[u][5]+=len(tx.split())
U=list(meta); M=[meta[u] for u in U]
R=np.array([i for i,m in enumerate(M) if m[3]=='review' and m[5]>=80 and m[4]]); print(len(R),'reviews of 80 words or more')
A=X[R]; C=A-A.mean(0); C/=np.linalg.norm(C,axis=1,keepdims=True)
w,v=np.linalg.eigh(C.T@C); P=v[:,-5:]; D=C-(C@P)@P.T; D/=np.linalg.norm(D,axis=1,keepdims=True)
def show(k,j,s): m=M[R[j]]; return f'   {s:+.3f} {m[0]} {m[1]} p.{m[2]} | {m[4]}'
out=[]
for q in sys.argv[1:]:
    ii=[k for k,i in enumerate(R) if q.lower() in M[i][4].lower()]
    if not ii: out.append(f'## {q}: not found'); continue
    k=ii[0]; out.append(f'## {M[R[k]][4]} ({M[R[k]][0]} {M[R[k]][1]} p.{M[R[k]][2]})')
    for name,Z in [('(a) raw cosine, lowest',A),('(b) centred on the reviews, most negative',C),('(c) centred, 5 components removed, most negative',D)]:
        s=Z@Z[k]; o=np.argsort(s); out.append(' '+name); out+=[show(k,j,s[j]) for j in o[:6]]
    s=C@C[k]; o=np.argsort(-s); out.append(' nearest (centred)'); out+=[show(k,j,s[j]) for j in o[1:5]]
print('\n'.join(out)); open(sys.argv[0].replace('scripts/test_opposition.py','donnees/test_opposition.txt'),'w').write('\n'.join(out))
