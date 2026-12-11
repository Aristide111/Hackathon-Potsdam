"""
FR : Index vectoriel EcoMedia (SigLIP 2, 768 dimensions) chargé en mémoire.
     Le catalogue, le manifeste et les « shards » de vecteurs sont téléchargés depuis le cloud
     (prelia.fr) puis mis en cache sur disque. Aucune image n'est stockée localement.
EN : In-memory EcoMedia vector index (SigLIP 2, 768 dimensions).
     The catalogue, manifest and vector shards are downloaded from the cloud (prelia.fr) and
     cached on disk. No image is stored locally.
"""
import json
import logging
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

import numpy as np
from tqdm import tqdm

log = logging.getLogger(__name__)


def safe_http_url(value):
    """
    FR : Retourne l'URL si elle est de type http(s) avec un hôte, sinon None. Protège contre les
         schémas dangereux (javascript:, data:) venant de données externes et injectés dans un href.
    EN : Returns the URL if it is http(s) with a host, otherwise None. Protects against dangerous
         schemes (javascript:, data:) coming from external data and injected into an href.
    """
    if not value:
        return None
    value = str(value).strip()
    parsed = urlparse(value)
    if parsed.scheme in ("http", "https") and parsed.netloc:
        return value
    return None


def _is_safe_relative(name) -> bool:
    """
    FR : Vrai si `name` est un chemin relatif sans « .. » (évite de sortir du dossier de cache
         ou de l'URL de base avec un catalogue malveillant).
    EN : True if `name` is a relative path without «..» (prevents escaping the cache folder or
         the base URL with a malicious catalogue).
    """
    path = Path(str(name))
    return bool(path.parts) and not path.is_absolute() and ".." not in path.parts


class EcomediaIndex:
    """
    FR : Charge tous les vecteurs d'images et répond aux recherches par similarité cosinus.
    EN : Loads every image vector and answers cosine-similarity searches.
    """

    BASE_URL = "https://prelia.fr/ecomedia/assets/data"
    DIM = 768
    NO_YEAR = -1  # FR : valeur interne « année inconnue » / EN : internal "unknown year" marker

    def __init__(self, periodicals=None, cache_dir=None):
        """
        FR : Prépare l'index (sans rien charger). `periodicals` limite aux périodiques donnés
             (None = tous). `cache_dir` : dossier de cache des fichiers téléchargés.
        EN : Prepares the index (loads nothing yet). `periodicals` restricts to the given
             periodicals (None = all). `cache_dir`: cache folder for downloaded files.
        """
        self.periodicals = set(periodicals) if periodicals else None
        self.cache_dir = Path(cache_dir or Path(__file__).resolve().parent / ".cache" / "ecomedia")
        self.cache_dir.mkdir(parents=True, exist_ok=True)

        self.manifest = None
        self.items = []
        self.vectors = None          # (N, 768) float32, L2-normalisés / L2-normalised
        self._years = None           # (N,) int32
        self._periodicals = None     # (N,) tableau de chaînes / array of strings

    # ------------------------------------------------------------------ téléchargement / download
    def _download(self, url, destination, label=None):
        """
        FR : Télécharge `url` vers `destination` (avec barre de progression intitulée `label`) sauf si le
             fichier est déjà en cache. Écrit dans un fichier temporaire puis renomme, pour ne jamais
             garder un fichier tronqué en cache.
        EN : Downloads `url` to `destination` (with a progress bar titled `label`) unless already cached.
             Writes to a temporary file then renames it, so a truncated file is never kept in the cache.
        """
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)

        if destination.exists() and destination.stat().st_size > 0:
            return destination

        request = urllib.request.Request(url, headers={"User-Agent": "EcoMedia-Flask-Search/1.0"})
        tmp = destination.with_name(destination.name + ".part")
        try:
            with urllib.request.urlopen(request, timeout=120) as response, tmp.open("wb") as out:
                total = int(response.headers.get("Content-Length") or 0) or None
                with tqdm(total=total, unit="B", unit_scale=True, unit_divisor=1024,
                          desc=label or f"Téléchargement de {destination.name}", leave=False, disable=None) as bar:
                    while chunk := response.read(256 * 1024):
                        out.write(chunk)
                        bar.update(len(chunk))
            tmp.replace(destination)
        finally:
            tmp.unlink(missing_ok=True)
        return destination

    def _load_json(self, filename, required=True):
        """
        FR : Télécharge (ou lit en cache) un JSON de BASE_URL et le retourne. Si `required` est
             faux, retourne None en cas d'échec au lieu de lever l'exception.
        EN : Downloads (or reads from cache) a JSON from BASE_URL and returns it. If `required`
             is false, returns None on failure instead of raising.
        """
        path = self.cache_dir / filename
        try:
            self._download(f"{self.BASE_URL}/{filename}", path, "Téléchargement du catalogue d'images")
        except Exception as exc:
            if not required:
                log.warning("%s indisponible / unavailable (%s)", filename, exc)
                return None
            raise
        with path.open("r", encoding="utf-8") as file:
            return json.load(file)

    # ------------------------------------------------------------------ shards
    def _shard_dtype(self, shard_name):
        """
        FR : Détermine le type numérique d'un shard (float16 ou float32) d'après le manifeste :
             d'abord l'entrée du shard, puis le type global, sinon float16 par défaut.
        EN : Determines a shard's numeric type (float16 or float32) from the manifest: first the
             shard's own entry, then the global type, otherwise float16 by default.
        """
        if not isinstance(self.manifest, dict):
            return np.float16

        shards = self.manifest.get("shards")
        wanted = {shard_name, Path(shard_name).name}
        entry = None

        if isinstance(shards, dict):
            entry = shards.get(shard_name) or shards.get(Path(shard_name).name)
        elif isinstance(shards, list):
            for candidate in shards:
                if not isinstance(candidate, dict):
                    continue
                name = (candidate.get("shard") or candidate.get("path")
                        or candidate.get("file") or candidate.get("name"))
                if name and (name in wanted or Path(str(name)).name in wanted):
                    entry = candidate
                    break

        entry_dtype = str(entry.get("dtype", "")).lower() if isinstance(entry, dict) else ""
        global_dtype = str(self.manifest.get("dtype", "")).lower()
        for raw in (entry_dtype, global_dtype):
            if raw in ("float16", "f16"):
                return np.float16
            if raw in ("float32", "f32"):
                return np.float32
        return np.float16

    def _load_shard(self, shard_name):
        """
        FR : Télécharge un shard binaire et le convertit en tableau float32 (n, 768).
             Lève ValueError si la taille n'est pas un multiple de 768.
        EN : Downloads a binary shard and converts it into a float32 array (n, 768).
             Raises ValueError if the size is not a multiple of 768.
        """
        shard_path = self.cache_dir / Path(shard_name).name
        self._download(f"{self.BASE_URL}/{shard_name}", shard_path, "Téléchargement des données d'images")

        dtype = self._shard_dtype(shard_name)
        raw = np.fromfile(shard_path, dtype=dtype)
        if raw.size % self.DIM != 0:
            raise ValueError(f"Shard invalide : {shard_name} ({raw.size} valeurs, pas un multiple de {self.DIM}).")
        return raw.reshape(-1, self.DIM).astype(np.float32)

    @staticmethod
    def _to_year(value, default):
        """
        FR : Convertit une année en entier ; `default` si absente ou invalide.
        EN : Converts a year to an integer; `default` if missing or invalid.
        """
        try:
            return int(value)
        except (TypeError, ValueError):
            return default

    # ------------------------------------------------------------------ chargement / loading
    def load(self):
        """
        FR : Charge manifeste, catalogue et shards, normalise chaque vecteur (norme L2) et prépare
             les tableaux de filtrage (années, périodiques). Ignore les lignes invalides (shard
             inconnu, ligne hors limites, vecteur nul ou non fini). Retourne `self`.
        EN : Loads manifest, catalogue and shards, L2-normalises every vector and prepares the
             filtering arrays (years, periodicals). Skips invalid rows (unknown shard, row out of
             range, zero or non-finite vector). Returns `self`.
        """
        self.manifest = self._load_json("manifest.json", required=False)
        catalogue = self._load_json("catalogue.json", required=True)

        if isinstance(catalogue, dict):
            catalogue = catalogue.get("images", catalogue.get("items", catalogue.get("data", [])))
        if not isinstance(catalogue, list):
            raise ValueError("Format catalogue.json non reconnu.")

        total = len(catalogue)
        catalogue = [
            item for item in catalogue
            if item.get("shard") and _is_safe_relative(item["shard"])
            and (not self.periodicals or item.get("periodical") in self.periodicals)
        ]
        if not catalogue:
            raise ValueError("Aucune image ne correspond au catalogue / périodiques demandés.")

        shard_names = sorted({item["shard"] for item in catalogue})
        log.info("Catalogue EcoMedia : %d/%d images, %d shards.", len(catalogue), total, len(shard_names))
        shards = {}
        for name in tqdm(shard_names, desc="Lecture des données d'images", unit="fichier", disable=None):
            shards[name] = self._load_shard(name)

        vectors, items, skipped = [], [], 0
        for item in tqdm(catalogue, desc="Préparation de la recherche d'images", unit="img", disable=None):
            shard, row = shards.get(item["shard"]), item.get("row")
            if shard is None or row is None:
                skipped += 1
                continue
            row = int(row)
            if not 0 <= row < len(shard):
                skipped += 1
                continue
            vector = shard[row]
            norm = float(np.linalg.norm(vector))
            if not np.all(np.isfinite(vector)) or norm == 0.0:
                skipped += 1
                continue
            vectors.append(vector / norm)
            items.append(item)

        if not vectors:
            raise ValueError("Aucun vecteur valide n'a été chargé.")

        self.vectors = np.asarray(vectors, dtype=np.float32)
        self.items = items
        self._years = np.array([self._to_year(i.get("year"), self.NO_YEAR) for i in items], dtype=np.int32)
        self._periodicals = np.array([str(i.get("periodical") or "") for i in items])
        log.info("✔ Index EcoMedia prêt : %d vecteurs de %d dimensions (%d ignorés).",
                 len(items), self.vectors.shape[1], skipped)
        return self

    # ------------------------------------------------------------------ recherche / search
    def _mask(self, year_min=None, year_max=None, periodicals=None):
        """
        FR : Masque booléen des images retenues par les filtres (année min/max, périodiques).
             Les images sans année sont conservées.
        EN : Boolean mask of the images kept by the filters (min/max year, periodicals).
             Images without a year are kept.
        """
        mask = np.ones(len(self.items), dtype=bool)
        if periodicals:
            mask &= np.isin(self._periodicals, list(periodicals))
        unknown_year = self._years == self.NO_YEAR
        if year_min is not None:
            mask &= unknown_year | (self._years >= int(year_min))
        if year_max is not None:
            mask &= unknown_year | (self._years <= int(year_max))
        return mask

    def _result(self, index, score):
        """
        FR : Construit le dict de résultat d'une image (métadonnées du catalogue, URL source validée,
             URL de la miniature). `score` vaut None pour un affichage brut.
        EN : Builds an image's result dict (catalogue metadata, validated source URL, thumbnail URL).
             `score` is None for a raw listing.
        """
        item = self.items[index]
        thumbnail = item.get("thumbnail")
        return {
            "id": item.get("id"),
            "score": score,
            "periodical": item.get("periodical"),
            "year": item.get("year"),
            "issue": item.get("issue"),
            "page": item.get("page"),
            "caption": item.get("caption"),
            "source": item.get("source"),
            "source_url": safe_http_url(item.get("source_url")),
            "thumbnail_url": (f"{self.BASE_URL}/{thumbnail}"
                              if thumbnail and _is_safe_relative(thumbnail) else None),
        }

    def browse(self, limit=12, year_min=None, year_max=None):
        """
        FR : Résultats BRUTS, sans requête : les `limit` premières images du catalogue (dans l'ordre
             du catalogue) qui respectent le filtre d'année. Aucun score.
        EN : RAW results, without a query: the first `limit` catalogue images (in catalogue order)
             that satisfy the year filter. No score.
        """
        if self.vectors is None:
            raise RuntimeError("L'index EcoMedia n'est pas chargé.")
        positions = np.flatnonzero(self._mask(year_min, year_max))[:max(1, int(limit))]
        return [self._result(int(i), None) for i in positions]

    def search(self, query_vector, limit=12, year_min=None, year_max=None, periodicals=None):
        """
        FR : Retourne les `limit` images les plus proches (similarité cosinus) du vecteur de requête.
             Filtres optionnels : année min/max (les images sans année sont conservées) et liste de
             périodiques. Lève ValueError si le vecteur est de mauvaise dimension, non fini ou nul.
        EN : Returns the `limit` closest images (cosine similarity) to the query vector.
             Optional filters: min/max year (images without a year are kept) and a list of
             periodicals. Raises ValueError if the vector has the wrong dimension, is non-finite or null.
        """
        if self.vectors is None:
            raise RuntimeError("L'index EcoMedia n'est pas chargé.")

        query = np.asarray(query_vector, dtype=np.float32).reshape(-1)
        if query.shape[0] != self.DIM:
            raise ValueError(f"Dimension incorrecte : {query.shape[0]} (attendu : {self.DIM}).")
        if not np.all(np.isfinite(query)):
            raise ValueError("Le vecteur de recherche contient des NaN ou infinis.")
        norm = float(np.linalg.norm(query))
        if norm == 0.0:
            raise ValueError("Le vecteur de recherche est nul.")
        query /= norm

        scores = self.vectors @ query
        candidates = np.flatnonzero(self._mask(year_min, year_max, periodicals))
        if candidates.size == 0:
            return []

        count = min(max(1, int(limit)), candidates.size)
        candidate_scores = scores[candidates]
        selected = np.argpartition(-candidate_scores, count - 1)[:count]
        selected = selected[np.argsort(-candidate_scores[selected])]
        return [self._result(int(candidates[p]), float(scores[candidates[p]])) for p in selected]

    # ------------------------------------------------------------------ informations / information
    def year_range(self):
        """
        FR : Retourne (année la plus ancienne, année la plus récente) du catalogue, ou (None, None)
             si aucune année n'est connue. Sert à afficher les dates extrêmes dans le formulaire.
        EN : Returns (earliest year, latest year) of the catalogue, or (None, None) if no year is
             known. Used to show the extreme dates in the form.
        """
        if self._years is None:
            return None, None
        known = self._years[self._years != self.NO_YEAR]
        if known.size == 0:
            return None, None
        return int(known.min()), int(known.max())

    def periodical_names(self):
        """
        FR : Liste triée des noms de périodiques (sources) présents dans l'index.
        EN : Sorted list of the periodical (source) names present in the index.
        """
        if self._periodicals is None:
            return []
        return sorted(name for name in set(self._periodicals.tolist()) if name)
