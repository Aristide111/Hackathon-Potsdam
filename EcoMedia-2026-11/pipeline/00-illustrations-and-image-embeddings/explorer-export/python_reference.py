import json,time
from pathlib import Path
import numpy as np
import torch
from transformers import AutoModel,AutoProcessor
root=Path(__file__).resolve().parents[1];b=Path('/path/to/ecomedia/image_vector/siglip');meta=json.loads((b/'metadata_embedded.json').read_text());ids=[i for i,x in enumerate(meta) if x['periodical_title']=='LaGueuleOuverte'];v=np.load(b/'embeddings_image.npy',mmap_mode='r')[ids];v=v/np.linalg.norm(v,axis=1,keepdims=True);modelid='google/siglip2-base-patch16-224';processor=AutoProcessor.from_pretrained(modelid,local_files_only=True);model=AutoModel.from_pretrained(modelid,torch_dtype=torch.float32,local_files_only=True).eval();results=[]
for query in ['nuclear power plant','a factory emitting smoke','a tree in a forest']:
 t=time.time();inputs=processor(text=[query],return_tensors='pt',padding='max_length',truncation=True,max_length=64)
 with torch.no_grad():
  q=model.get_text_features(**inputs)
  if not isinstance(q,torch.Tensor):q=q.pooler_output
  q=(q/q.norm(dim=-1,keepdim=True)).float().numpy()[0]
 scores=v@q;top=np.argsort(-scores)[:10];results.append({'query':query,'vector':q.tolist(),'seconds':time.time()-t,'top':[{'id':meta[ids[int(i)]]['output_image'],'score':float(scores[i])} for i in top]})
(root/'python-reference.json').write_text(json.dumps(results));print([(x['query'],x['seconds'],x['top'][0]) for x in results],flush=True)
