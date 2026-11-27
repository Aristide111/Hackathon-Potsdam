"""Run the full encoding job, then rebuild the local static preview."""
import os,subprocess,sys,json
from pathlib import Path
root=Path(__file__).resolve().parents[1];corpus=Path('/path/to/ecomedia/image_vector/siglip')
subprocess.run([sys.executable,str(root/'scripts/encode_corpus.py'),'--corpus',str(corpus),'--output',str(root/'data'),'--workers','1','--interval','1.5'],check=True)
subprocess.run([sys.executable,str(root/'scripts/export_site_data.py'),'--corpus',str(corpus),'--database',str(root/'data/embeddings.sqlite'),'--themes',str(root/'data/themes.json'),'--output',str(root/'docs/assets/data')],check=True)
env=os.environ.copy();env['PYTHONPATH']='/private/tmp/ecomedia-mkdocs'
subprocess.run([sys.executable,'-m','mkdocs','build','--strict','-f',str(root/'mkdocs.yml')],env=env,check=True)
print('FULL_RUN_FINISHED',flush=True)
