"""Reduce the unit matrix to 50 principal components, then project it to 2D with UMAP."""
import numpy as np,time,umap
t=time.time(); X=np.load('/tmp/X.npy'); mu=X.mean(0); Xc=X-mu
C=(Xc[::5].T@Xc[::5]); w,v=np.linalg.eigh(C); P=Xc@v[:,-50:]
print('pca',time.time()-t,flush=True)
Y=umap.UMAP(n_neighbors=15,min_dist=0.1,metric='euclidean',random_state=None,n_jobs=-1,low_memory=True).fit_transform(P)
np.save('/tmp/Y.npy',Y); print('fini',time.time()-t,flush=True)
