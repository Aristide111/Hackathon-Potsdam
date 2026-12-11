import atexit
import hmac
import io
import logging
import os
import secrets
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

# FR : réduit le bruit des bibliothèques dans le terminal (avant leur import).
# EN : reduces library noise in the terminal (before they are imported).
os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

from dotenv import load_dotenv  # noqa: E402
from flask import Flask, abort, render_template, request, session
from PIL import Image, UnidentifiedImageError
from tqdm import tqdm
from tqdm.contrib.logging import logging_redirect_tqdm
from werkzeug.utils import secure_filename

from connect_2_db import WeaviateUnavailable, connect_to_weaviate, is_unavailable, UNAVAILABLE_MESSAGE
from ecomedia_vectors import EcomediaIndex, safe_http_url
from embed_text import FlaskPeriodicalSearch
from rest_api import PeriodicalSearch
from siglip_index import SiglipIndex

load_dotenv()
logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"),
                    format="%(asctime)s %(levelname)-7s %(message)s", datefmt="%H:%M:%S")
for _noisy in ("httpx", "httpcore", "urllib3", "weaviate", "filelock"):
    logging.getLogger(_noisy).setLevel(logging.WARNING)
log = logging.getLogger("ecomedia")

# ---------------------------------------------------------------- configuration
ROOT_URL = os.environ.get("ROOT_URL", "").strip().rstrip("/")
if not ROOT_URL:
    log.warning("ROOT_URL non défini : les images et PDF stockés dans le cloud ne seront pas affichés.")

IMAGE_COLLECTION = "Image"
ALLOWED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
ALLOWED_IMAGE_FORMATS = {"PNG", "JPEG", "WEBP"}
MAX_LIMIT = 500
DEFAULT_LIMIT = 12
Image.MAX_IMAGE_PIXELS = None  # FR : aucune limite de taille d'image / EN : no image size limit

app = Flask(__name__)

_secret = os.environ.get("SECRET_KEY")
if not _secret:
    _secret = secrets.token_hex(32)
    log.warning("SECRET_KEY non défini : clé temporaire générée (sessions perdues au redémarrage).")
app.config.update(
    SECRET_KEY=_secret,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE") == "1",
)

# ---------------------------------------------------------------- services (chargés une fois)
with logging_redirect_tqdm():
    boot = tqdm(total=3, unit="étape", disable=None, bar_format="{desc:<54}{bar:24} {n_fmt}/{total_fmt}")

    boot.set_description_str("Connexion à la base Weaviate")
    try:
        client = connect_to_weaviate()
    except WeaviateUnavailable as exc:
        boot.close()
        sys.exit(str(exc))
    atexit.register(client.close)
    siglip_index = SiglipIndex(client)
    boot.update()

    boot.set_description_str("Chargement des modèles d'intelligence artificielle")
    search_service = FlaskPeriodicalSearch(client)
    boot.update()

    boot.set_description_str("Chargement des images EcoMedia")
    ecomedia_index = EcomediaIndex(
        periodicals=None,  # None = tous les périodiques du catalogue / all periodicals in the catalogue
        cache_dir=Path(__file__).resolve().parent / ".cache" / "ecomedia",
    ).load()
    boot.update()

    boot.set_description_str("✔ Application prête")
    boot.close()

YEAR_MIN, YEAR_MAX = ecomedia_index.year_range()   # dates extrêmes du catalogue / catalogue extreme dates
SOURCES = ecomedia_index.periodical_names()        # noms des sources / source names

COLLECTIONS = [IMAGE_COLLECTION] + list(PeriodicalSearch.TEXT_COLLECTIONS) + [
    name for name in PeriodicalSearch.FIELDS if name not in PeriodicalSearch.TEXT_COLLECTIONS
]


def _default_form():
    """
    FR : Valeurs initiales du formulaire : collection Image, pas de texte, années extrêmes du
         catalogue, 12 résultats.
    EN : Initial form values: Image collection, no text, the catalogue's extreme years, 12 results.
    """
    return {
        "collection_name": IMAGE_COLLECTION, "text": "",
        "year_min": str(YEAR_MIN or ""), "year_max": str(YEAR_MAX or ""), "limit": str(DEFAULT_LIMIT),
    }


# ---------------------------------------------------------------- sécurité / security
def _origin(url):
    """
    FR : Retourne « schéma://hôte » d'une URL (ou "" si invalide), pour la politique CSP.
    EN : Returns "scheme://host" of a URL (or "" if invalid), for the CSP policy.
    """
    parsed = urlparse(url)
    return f"{parsed.scheme}://{parsed.netloc}" if parsed.scheme and parsed.netloc else ""


_IMG_SOURCES = " ".join(filter(None, ["'self'", "data:", "blob:", _origin(ROOT_URL), "https://prelia.fr"]))
CSP = (f"default-src 'self'; img-src {_IMG_SOURCES}; style-src 'self'; script-src 'self'; "
       "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")


def _csrf_token():
    """
    FR : Retourne le jeton CSRF de la session (le crée au besoin). Exposé aux templates.
    EN : Returns the session's CSRF token (creating it if needed). Exposed to templates.
    """
    token = session.get("_csrf")
    if not token:
        token = session["_csrf"] = secrets.token_urlsafe(32)
    return token


app.jinja_env.globals["csrf_token"] = _csrf_token


@app.before_request
def _check_csrf():
    """
    FR : Refuse (400) tout POST dont le jeton CSRF est absent ou différent de celui de la session.
    EN : Rejects (400) any POST whose CSRF token is missing or differs from the session's.
    """
    if request.method == "POST":
        expected = session.get("_csrf", "")
        sent = request.form.get("csrf_token", "")
        if not expected or not hmac.compare_digest(expected, sent):
            abort(400)


@app.after_request
def _security_headers(response):
    """
    FR : Ajoute les en-têtes de sécurité (CSP, anti-sniffing, anti-iframe, referrer) et interdit la
         mise en cache des pages dynamiques.
    EN : Adds security headers (CSP, anti-sniffing, anti-framing, referrer) and forbids caching of
         dynamic pages.
    """
    response.headers["Content-Security-Policy"] = CSP
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if request.endpoint != "static":
        response.headers["Cache-Control"] = "no-store"
    return response


# ---------------------------------------------------------------- utilitaires / helpers
def _parse_int(raw, label, minimum=None, maximum=None):
    """
    FR : Convertit un champ de formulaire en entier (None si vide) et vérifie les bornes.
         Lève ValueError avec un message lisible.
    EN : Converts a form field to an integer (None if empty) and checks the bounds.
         Raises ValueError with a readable message.
    """
    if raw is None or raw.strip() == "":
        return None
    try:
        value = int(raw.strip())
    except ValueError:
        raise ValueError(f"{label} : entier attendu.") from None
    if (minimum is not None and value < minimum) or (maximum is not None and value > maximum):
        raise ValueError(f"{label} : valeur entre {minimum} et {maximum} attendue.")
    return value


def _resolve_cloud_url(path_value):
    """
    FR : Transforme un chemin cloud en URL complète (ROOT_URL + chemin). Une URL http(s) est
         conservée ; tout autre schéma est refusé. None si impossible.
    EN : Turns a cloud path into a full URL (ROOT_URL + path). An http(s) URL is kept; any other
         scheme is rejected. None if impossible.
    """
    value = str(path_value or "").strip()
    if not value:
        return None
    if "://" in value or value.lower().startswith(("javascript:", "data:")):
        return safe_http_url(value)
    return f"{ROOT_URL}/{value.lstrip('/')}" if ROOT_URL else None


def _attach_resolved_urls(results):
    """
    FR : Ajoute à chaque résultat un dict « _urls » (image_path_url, pdf_path_url, …) pointant vers
         le cloud. Les fichiers ne sont jamais copiés en local.
    EN : Adds to each result a "_urls" dict (image_path_url, pdf_path_url, …) pointing to the
         cloud. Files are never copied locally.
    """
    path_keys = ("image_path", "pdf_path", "text_path", "access_url", "manifest")
    for item in results:
        properties = item.get("properties")
        if not isinstance(properties, dict):
            continue
        resolved = dict(properties.get("_urls") or {})
        for key in path_keys:
            url = _resolve_cloud_url(properties.get(key))
            if url:
                resolved[f"{key}_url"] = url
        if resolved:
            properties["_urls"] = resolved
    return results


def _merge(primary, secondary, limit):
    """
    FR : Fusionne deux listes de résultats (priorité à la première), sans doublon d'uuid, jusqu'à `limit`.
    EN : Merges two result lists (first one has priority), without duplicate uuids, up to `limit`.
    """
    merged, seen = [], set()
    for item in primary + secondary:
        identifier = item.get("uuid")
        if identifier is None or identifier in seen:
            continue
        seen.add(identifier)
        merged.append(item)
        if len(merged) >= limit:
            break
    return merged


def _read_uploaded_image(file):
    """
    FR : Lit l'image envoyée EN MÉMOIRE (rien n'est écrit sur disque) et la valide : extension
         autorisée, format réel PNG/JPEG/WEBP, image décodable. Aucune limite de taille.
         Retourne une image PIL RGB. Lève ValueError sinon.
    EN : Reads the uploaded image IN MEMORY (nothing is written to disk) and validates it: allowed
         extension, real format PNG/JPEG/WEBP, decodable image. No size limit.
         Returns an RGB PIL image. Raises ValueError otherwise.
    """
    extension = Path(file.filename).suffix.lower()
    if extension not in ALLOWED_IMAGE_EXTS:
        raise ValueError(f"Format non supporté ({extension or 'inconnu'}). "
                         f"Utilisez : {', '.join(sorted(ALLOWED_IMAGE_EXTS))}.")
    try:
        image = Image.open(io.BytesIO(file.read()))
        if image.format not in ALLOWED_IMAGE_FORMATS:
            raise ValueError("Le contenu du fichier n'est pas une image PNG, JPEG ou WEBP.")
        image.load()
        return image.convert("RGB")
    except (UnidentifiedImageError, OSError):
        raise ValueError("Fichier image illisible ou corrompu.") from None


def _search_images(text, year_min, year_max, limit, file):
    """
    FR : Recherche dans la collection Image, selon ce qui est fourni :
         - une image : similarité visuelle (le texte est ignoré, ce que signale `notice`) ;
         - un texte : similarité texte→image SigLIP 2 fusionnée avec les résultats BM25 de Weaviate
           (BM25 d'abord pour les requêtes ≤ 3 caractères) ;
         - rien : résultats BRUTS, les `limit` premières images du catalogue.
         Retourne (résultats, notice).
    EN : Searches the Image collection, depending on what is provided:
         - an image: visual similarity (text is ignored, which `notice` reports);
         - a text: SigLIP 2 text→image similarity merged with Weaviate BM25 results
           (BM25 first for queries ≤ 3 characters);
         - nothing: RAW results, the first `limit` catalogue images.
         Returns (results, notice).
    """
    if file and file.filename:
        vector = search_service.embed_image_siglip(_read_uploaded_image(file))
        eco = ecomedia_index.search(vector, limit=limit, year_min=year_min, year_max=year_max)
        results = siglip_index.fetch_ecomedia_results(eco, limit=limit)
        return results, ("Recherche par image : le texte est ignoré." if text else None)

    if not text:
        eco = ecomedia_index.browse(limit=limit, year_min=year_min, year_max=year_max)
        results = siglip_index.fetch_ecomedia_results(eco, limit=limit)
        return results, f"Aucun texte ni image : affichage des {len(results)} premières images."

    vector = search_service.embed_text_siglip(text)
    eco = ecomedia_index.search(vector, limit=limit, year_min=year_min, year_max=year_max)
    vector_results = siglip_index.fetch_ecomedia_results(eco, limit=limit)

    short_query = len(text) <= 3
    text_results = siglip_index.search_text_bm25(
        text, limit=limit, substrings=short_query or not vector_results
    )
    if short_query:
        return _merge(text_results, vector_results, limit), None
    return _merge(vector_results, text_results, limit), None


def _run_search(form_data, file):
    """
    FR : Valide le formulaire et lance la bonne recherche (images ou collection textuelle). Sans texte,
         une collection textuelle renvoie ses premiers objets bruts. Retourne (résultats avec URL
         cloud, notice, nom de l'image envoyée).
    EN : Validates the form and runs the right search (images or text collection). Without text, a
         text collection returns its first raw objects. Returns (results with cloud URLs, notice,
         uploaded image name).
    """
    collection = form_data["collection_name"]
    if collection not in COLLECTIONS:
        raise ValueError("Collection inconnue.")

    limit = _parse_int(form_data["limit"], "Nombre de résultats", 1, MAX_LIMIT) or DEFAULT_LIMIT
    year_min = _parse_int(form_data["year_min"], "Année de début", 1800, 2100)
    year_max = _parse_int(form_data["year_max"], "Année de fin", 1800, 2100)
    if year_min is not None and year_max is not None and year_min > year_max:
        raise ValueError("L'année de début doit être inférieure ou égale à l'année de fin.")
    if (year_min, year_max) == (YEAR_MIN, YEAR_MAX):
        year_min = year_max = None  # FR : plage complète = pas de filtre / EN: full range = no filter
    text = form_data["text"] or None
    has_file = bool(file and file.filename)
    uploaded_name = secure_filename(file.filename) if has_file else None

    if collection == IMAGE_COLLECTION:
        results, notice = _search_images(text, year_min, year_max, limit, file)
    else:
        if has_file:
            raise ValueError("La recherche par image est réservée à la collection Image.")
        if text:
            results = search_service.search(collection, text, year_min=year_min, year_max=year_max, limit=limit)
            notice = None
        else:
            results = search_service.browse(collection, year_min=year_min, year_max=year_max, limit=limit)
            notice = f"Aucun texte : affichage des {len(results)} premiers résultats."

    return _attach_resolved_urls(results), notice, uploaded_name


def _render_query(form_data=None, results=None, error=None, notice=None, uploaded_filename=None, status=200):
    """
    FR : Affiche la page de recherche avec l'état du formulaire, les résultats ou une erreur.
    EN : Renders the search page with the form state, the results or an error.
    """
    try:
        ready = client.is_ready()
    except Exception:
        ready = False
    page = render_template(
        "query.html", collections=COLLECTIONS, form_data=form_data or _default_form(), year_bounds=(YEAR_MIN, YEAR_MAX),
        results=results, error=error, notice=notice, uploaded_filename=uploaded_filename, ready=ready,
    )
    return page, status


# ---------------------------------------------------------------- routes
@app.route("/")
def index():
    """
    FR : Page d'accueil (bouton « Explore » vers la recherche).
    EN : Home page ("Explore" button leading to the search).
    """
    return render_template("index.html", sources=SOURCES)


@app.route("/query", methods=["GET", "POST"])
def query():
    """
    FR : Page de recherche. GET : formulaire vide. POST : lit le formulaire, lance la recherche et
         affiche les résultats ; les erreurs de saisie sont montrées telles quelles, les erreurs
         internes sont journalisées et remplacées par un message générique (pas de fuite d'infos).
    EN : Search page. GET: empty form. POST: reads the form, runs the search and shows the results;
         input errors are shown as is, internal errors are logged and replaced by a generic message
         (no information leak).
    """
    form_data = _default_form()
    if request.method != "POST":
        return _render_query(form_data)

    for key in form_data:
        form_data[key] = request.form.get(key, form_data[key]).strip()

    results = error = notice = uploaded = None
    started = time.perf_counter()
    try:
        results, notice, uploaded = _run_search(form_data, request.files.get("image_file"))
        log.info("Recherche %-10s « %s » → %d résultats en %.2f s",
                 form_data["collection_name"], uploaded or form_data["text"] or "(brut)",
                 len(results), time.perf_counter() - started)
    except ValueError as exc:
        error = str(exc)
    except Exception as exc:
        if is_unavailable(exc):
            log.error("Weaviate injoignable : %s", exc)
            error = UNAVAILABLE_MESSAGE
        else:
            log.exception("Erreur pendant la recherche")
            error = "Une erreur est survenue pendant la recherche. Réessayez dans un instant."
    return _render_query(form_data, results, error, notice, uploaded)


@app.errorhandler(400)
def _bad_request(_error):
    """
    FR : Requête invalide ou jeton CSRF expiré : invite à recharger la page.
    EN : Invalid request or expired CSRF token: asks the user to reload the page.
    """
    return _render_query(error="Requête invalide ou session expirée : réessayez.", status=400)
