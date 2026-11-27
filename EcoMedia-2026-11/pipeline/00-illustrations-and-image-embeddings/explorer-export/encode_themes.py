import os,json,urllib.request,time,argparse
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--output',type=Path,default=Path('data/themes.json'));a=p.parse_args()
queries=[('Nucléaire','Une centrale nucléaire et ses tours de refroidissement.'),('Forêts','Un arbre ou une forêt.'),('Paysages','Une photographie de paysage.'),('Agriculture','Des tracteurs et des machines agricoles dans un champ.'),('Énergies alternatives','Des panneaux solaires et des éoliennes.'),('Animaux','Des oiseaux et des animaux sauvages.'),('Pollution','Une usine polluante avec des cheminées et de la fumée.'),('Militantisme','Une manifestation et des pancartes écologistes.')];out=[]
for label,q in queries:
 time.sleep(1.5)
 req=urllib.request.Request('https://albert.api.etalab.gouv.fr/v1/embeddings',data=json.dumps({'model':'qwen3-vl-embedding-8b','input':q}).encode(),headers={'Authorization':'Bearer '+os.environ['ALBERT_API_KEY'],'Content-Type':'application/json'})
 with urllib.request.urlopen(req,timeout=90) as f:d=json.load(f)
 out.append({'label':label,'query':q,'vector':d['data'][0]['embedding']})
a.output.parent.mkdir(parents=True,exist_ok=True)
a.output.write_text(json.dumps(out,ensure_ascii=False));print(len(out),'themes encoded')
