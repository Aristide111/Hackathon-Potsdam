"""Download a pinned public ONNX export for a fully static browser test."""
import json,urllib.request,shutil
from pathlib import Path
repo='onnx-community/siglip2-base-patch16-224-ONNX'
with urllib.request.urlopen('https://huggingface.co/api/models/'+repo,timeout=30) as f:meta=json.load(f)
revision=meta['sha'];root=Path(__file__).resolve().parents[1]/'docs/assets/models/siglip2';root.mkdir(parents=True,exist_ok=True)
files=['config.json','preprocessor_config.json','tokenizer.json','tokenizer_config.json','special_tokens_map.json','onnx/text_model_quantized.onnx','onnx/vision_model_quantized.onnx']
for name in files:
 target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
 if not target.exists():
  with urllib.request.urlopen(f'https://huggingface.co/{repo}/resolve/{revision}/{name}',timeout=120) as r,open(str(target)+'.part','wb') as f:shutil.copyfileobj(r,f)
  Path(str(target)+'.part').replace(target)
 print(name,target.stat().st_size,flush=True)
(root/'provenance.json').write_text(json.dumps({'repository':repo,'revision':revision,'files':files},indent=2))
