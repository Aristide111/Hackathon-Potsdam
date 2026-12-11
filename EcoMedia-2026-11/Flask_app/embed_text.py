"""
FR : Modèles d'embedding. BGE-M3 (texte, 1024 dim.) pour les collections Weaviate textuelles ;
     SigLIP 2 (image et texte, 768 dim.) pour la recherche d'images.
EN : Embedding models. BGE-M3 (text, 1024 dim.) for the text Weaviate collections;
     SigLIP 2 (image and text, 768 dim.) for image search.
"""
import os

import torch
import torch.nn.functional as F
from dotenv import load_dotenv
from FlagEmbedding import BGEM3FlagModel
from huggingface_hub import snapshot_download
from PIL import Image
from tqdm import tqdm
from transformers import AutoModel, AutoProcessor

from rest_api import PeriodicalSearch

load_dotenv()

SIGLIP2_MODEL_ID = os.environ.get("IMAGE_EMBED_MODEL", "google/siglip2-base-patch16-224")
TEXT_TEMPLATE = "{}"
HF_BAR_TITLE = "Téléchargement des modèles d'intelligence artificielle via HuggingFace"
HF_IGNORED_FILES = ["*.onnx", "onnx/*", "*.msgpack", "*.ot", "*.h5", "*.gguf"]


class _SimpleBar(tqdm):
    """
    FR : Barre tqdm qui remplace les noms de fichiers techniques de HuggingFace par un titre unique,
         lisible, et disparaît une fois terminée.
    EN : tqdm bar that replaces HuggingFace's technical file names with a single readable title,
         and disappears once finished.
    """

    def __init__(self, *args, **kwargs):
        kwargs["desc"] = HF_BAR_TITLE
        kwargs["leave"] = False
        super().__init__(*args, **kwargs)


def download_models(model_ids) -> None:
    """
    FR : Télécharge (ou vérifie dans le cache) les modèles Hugging Face avec une barre de progression
         au titre simple. Les formats inutiles (ONNX, TensorFlow, Flax) sont ignorés. En cas d'échec
         (hors ligne, ancienne version de huggingface_hub), ne bloque pas : le chargement normal
         des modèles prend le relais et utilise le cache.
    EN : Downloads (or checks in the cache) the Hugging Face models with a simply-titled progress
         bar. Useless formats (ONNX, TensorFlow, Flax) are ignored. On failure (offline, old
         huggingface_hub version), does not block: the normal model loading takes over and uses
         the cache.
    """
    for model_id in model_ids:
        try:
            snapshot_download(model_id, ignore_patterns=HF_IGNORED_FILES, tqdm_class=_SimpleBar)
        except Exception:
            pass


class FlaskPeriodicalSearch(PeriodicalSearch):
    """
    FR : Service de recherche + calcul des embeddings (charge les modèles une seule fois au démarrage).
    EN : Search service + embedding computation (loads the models once at start-up).
    """

    def __init__(self, client, text_model_name: str = "BAAI/bge-m3",
                 image_model_name: str = SIGLIP2_MODEL_ID, use_fp16: bool = True):
        """
        FR : Charge BGE-M3 et SigLIP 2. Le GPU (CUDA) est utilisé s'il existe, sinon le CPU ;
             le mode fp16 n'est activé que sur GPU.
        EN : Loads BGE-M3 and SigLIP 2. The GPU (CUDA) is used when available, otherwise the CPU;
             fp16 is only enabled on GPU.
        """
        super().__init__(client)
        download_models([text_model_name, image_model_name])
        self.device = "cuda" if torch.cuda.is_available() else "cpu"

        self.text_model = BGEM3FlagModel(text_model_name, use_fp16=use_fp16 and self.device == "cuda")
        self.siglip_processor = AutoProcessor.from_pretrained(image_model_name)
        self.siglip_model = AutoModel.from_pretrained(image_model_name).to(self.device).eval()

    def embed_text(self, text: str) -> list[float]:
        """
        FR : Vecteur dense BGE-M3 (1024 dim.) d'un texte, pour les recherches vectorielle/hybride
             dans les collections textuelles Weaviate.
        EN : BGE-M3 dense vector (1024 dim.) of a text, for vector/hybrid searches in the text
             Weaviate collections.
        """
        output = self.text_model.encode(
            [text], batch_size=1, max_length=8192,
            return_dense=True, return_sparse=False, return_colbert_vecs=False,
        )
        return output["dense_vecs"][0].tolist()

    @staticmethod
    def _as_tensor(out):
        """
        FR : Extrait un tenseur de la sortie de SigLIP, qui selon la version de transformers est
             soit un tenseur, soit un objet avec pooler_output / image_embeds / text_embeds.
        EN : Extracts a tensor from SigLIP's output, which depending on the transformers version
             is either a tensor or an object with pooler_output / image_embeds / text_embeds.
        """
        if isinstance(out, torch.Tensor):
            return out
        for attr in ("pooler_output", "image_embeds", "text_embeds"):
            value = getattr(out, attr, None)
            if isinstance(value, torch.Tensor):
                return value
        raise TypeError(f"Sortie SigLIP inattendue / unexpected SigLIP output: {type(out)}")

    def embed_image_siglip(self, image: Image.Image) -> list[float]:
        """
        FR : Vecteur SigLIP 2 (768 dim., normalisé L2) d'une image PIL déjà ouverte. L'image reste
             en mémoire : aucun fichier n'est écrit sur le disque.
        EN : SigLIP 2 vector (768 dim., L2-normalised) of an already opened PIL image. The image
             stays in memory: no file is written to disk.
        """
        inputs = self.siglip_processor(images=image.convert("RGB"), return_tensors="pt").to(self.device)
        with torch.no_grad():
            features = self._as_tensor(self.siglip_model.get_image_features(**inputs))
            features = F.normalize(features, dim=-1)
        return features[0].cpu().tolist()

    def embed_text_siglip(self, text: str) -> list[float]:
        """
        FR : Vecteur SigLIP 2 (768 dim., normalisé L2) d'un texte, comparable aux vecteurs d'images.
             Le texte est mis en minuscules et complété/tronqué à 64 jetons (exigence de SigLIP).
        EN : SigLIP 2 vector (768 dim., L2-normalised) of a text, comparable to image vectors.
             The text is lower-cased and padded/truncated to 64 tokens (a SigLIP requirement).
        """
        inputs = self.siglip_processor(
            text=[TEXT_TEMPLATE.format(text.lower())],
            padding="max_length", max_length=64, truncation=True, return_tensors="pt",
        ).to(self.device)
        with torch.no_grad():
            features = self._as_tensor(self.siglip_model.get_text_features(**inputs))
            features = F.normalize(features, dim=-1)
        return features[0].cpu().tolist()
