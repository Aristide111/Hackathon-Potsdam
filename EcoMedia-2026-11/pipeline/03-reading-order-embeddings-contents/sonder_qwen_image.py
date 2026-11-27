"""Probe the deployed Qwen route with a real scan and an image-only visual question."""
import base64
import json
from pathlib import Path
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

pilot=Path(sys.argv[1])
pdf=pilot.parents[1]/"corpus/pdfs/Coevolution_Quarterly/1974_CoevolutionQuarterly_1.pdf"
jpeg=subprocess.check_output(["/opt/homebrew/bin/pdftoppm","-f","3","-l","3","-singlefile","-cropbox","-scale-to","1700","-jpeg",str(pdf)])
key=subprocess.check_output(["security","find-generic-password","-s","recherche-shs","-a","ilaas","-w"],text=True).strip()
data=dict(model="qwen-3.8-27b",temperature=0,max_tokens=900,chat_template_kwargs={"enable_thinking":False},
          messages=[dict(role="user",content=[
              dict(type="text",text="Examine uniquement le fac-similé joint. Renvoie un JSON avec le titre de la première rubrique imprimée dans la colonne de gauche, les deux premiers couples titre et folio à sa droite et le premier titre suivi d'une signature complète avec son auteur et son folio. Si tu ne peux pas lire l'image, dis-le explicitement en JSON."),
              dict(type="image_url",image_url=dict(url="data:image/jpeg;base64,"+base64.b64encode(jpeg).decode()))
          ])])
req=Request("https://llm.ilaas.fr/v1/chat/completions",data=json.dumps(data).encode(),headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"})
start=time.monotonic()
try:
    with urlopen(req, timeout=100) as response:
        payload=json.load(response)
        choice=payload["choices"][0]
        record=dict(ok=True, model=payload.get("model"), text=choice["message"].get("content"),
                    usage=payload.get("usage"), finish_reason=choice.get("finish_reason"),
                    seconds=round(time.monotonic()-start,2))
except HTTPError as error:
    body=error.read(4096).decode(errors="replace")
    try:
        detail=json.loads(body)
        if isinstance(detail,dict):
            detail=detail.get("error", detail.get("detail",detail))
        if isinstance(detail,dict):
            detail=detail.get("message",detail)
        body=str(detail)
    except ValueError:
        pass
    record=dict(ok=False, status=error.code, message=body[:380])
except URLError as error:
    record=dict(ok=False,message=str(error.reason))
(pilot/"sonde-image-qwen.json").write_text(json.dumps(record,ensure_ascii=False,indent=2))
print(json.dumps(record,ensure_ascii=False))
