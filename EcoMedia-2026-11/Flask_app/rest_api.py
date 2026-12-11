"""
FR : Recherche dans les collections textuelles de Weaviate Cloud (hors images, gérées par EcoMedia).
EN : Search in Weaviate Cloud's text collections (images are handled by EcoMedia, not here).
"""
import logging
from typing import Any

import weaviate
from weaviate.classes.query import Filter, MetadataQuery, QueryReference

log = logging.getLogger(__name__)


class PeriodicalSearch:
    """
    FR : Service central de recherche documentaire et d'enrichissement via Weaviate Cloud.
         Les classes filles doivent implémenter `embed_text`.
    EN : Central document-search and enrichment service on Weaviate Cloud.
         Subclasses must implement `embed_text`.
    """

    ALPHA = 0.5  # FR : poids hybride fixe / EN : fixed hybrid weight

    TEXT_COLLECTIONS = ("Article", "Sentence", "TableOfContentsEntry")

    # FR : propriétés renvoyées par collection / EN : properties returned per collection
    FIELDS: dict[str, list[str]] = {
        "Caption": ["caption_text", "bbox_x1", "bbox_x2", "bbox_y1", "bbox_y2"],
        "Page": ["page_number", "image_path", "text_path", "page_height", "page_width"],
        "Issue": ["issue_number", "publication_year", "pdf_path", "pages"],
        "Periodical": ["title", "publisher", "access_url"],
        "Article": ["title", "author", "start_page", "end_page", "topic", "category", "text", "type", "is_complete"],
        "Author": ["full_name", "first_name", "middle_name", "last_name", "birth_year", "death_year", "biography"],
        "Category": ["title", "description"],
        "Sentence": ["text", "sentence_number", "question"],
        "TableOfContents": [],
        "TableOfContentsEntry": [
            "entry_order", "section", "folio", "page_number", "titles",
            "authors_printed", "article_match_status", "article_match_confidence",
        ],
    }

    # FR : (propriété de référence, collection cible, propriétés retournées)
    # EN : (reference property, target collection, returned properties)
    OUTGOING_REFS: dict[str, list[tuple[str, str, list[str]]]] = {
        "Page": [
            ("hasImage", "Image", ["tag", "topic", "image_path", "image_height", "image_width"]),
            ("hasTextBlock", "TextBlock", ["text", "type", "topic", "order"]),
        ],
        "Issue": [
            ("hasArticle", "Article", ["title", "author", "start_page", "end_page", "topic", "type"]),
            ("hasPage", "Page", ["page_number", "image_path", "text_path"]),
            ("hasTableOfContents", "TableOfContents", []),
        ],
        "Periodical": [("hasIssue", "Issue", ["issue_number", "publication_year", "pdf_path"])],
        "Article": [
            ("hasAuthor", "Author", ["full_name", "first_name", "last_name", "birth_year", "death_year", "biography"]),
            ("hasTextBlock", "TextBlock", ["text", "type", "topic", "order"]),
            ("hasPage", "Page", ["page_number", "image_path", "text_path"]),
        ],
        "TextBlock": [("hasSentence", "Sentence", ["text", "sentence_number", "question"])],
        "TableOfContents": [
            ("hasPage", "Page", ["page_number", "image_path", "text_path"]),
            ("hasEntry", "TableOfContentsEntry",
             ["entry_order", "section", "folio", "page_number", "titles", "authors_printed"]),
        ],
        "TableOfContentsEntry": [
            ("hasPage", "Page", ["page_number", "image_path", "text_path"]),
            ("hasArticle", "Article", ["title", "author", "start_page", "end_page", "type"]),
        ],
    }

    PRIMITIVE_TYPES = {
        "text", "text[]", "int", "int[]", "number", "number[]", "boolean", "boolean[]",
        "date", "date[]", "uuid", "uuid[]", "blob", "geoCoordinates", "phoneNumber",
        "object", "object[]",
    }

    def __init__(self, client: weaviate.WeaviateClient):
        """
        FR : Mémorise le client Weaviate et initialise le cache de schéma.
        EN : Stores the Weaviate client and initialises the schema cache.
        """
        self.client = client
        self._schema_cache: dict[str, tuple[set[str], set[str]] | None] = {}

    def embed_text(self, text: str) -> list[float]:
        """
        FR : À implémenter dans la classe fille : retourne le vecteur d'un texte.
        EN : To implement in the subclass: returns the vector of a text.
        """
        raise NotImplementedError("Connect your text embedding model here.")

    # ------------------------------------------------------------ schéma / schema
    def _schema(self, collection_name: str) -> tuple[set[str], set[str]] | None:
        """
        FR : Retourne (propriétés scalaires, références) réelles d'une collection, lues dans Weaviate
             et mises en cache ; None si indisponible. Selon la version de Weaviate, les références
             apparaissent dans cfg.properties (type = nom de collection) ou cfg.references : les deux
             cas sont gérés.
        EN : Returns the real (scalar properties, references) of a collection, read from Weaviate and
             cached; None if unavailable. Depending on the Weaviate version, references appear in
             cfg.properties (type = collection name) or cfg.references: both cases are handled.
        """
        if collection_name in self._schema_cache:
            return self._schema_cache[collection_name]

        result = None
        try:
            cfg = self.client.collections.use(collection_name).config.get()
            props: set[str] = set()
            refs: set[str] = {r.name for r in getattr(cfg, "references", []) or []}
            for prop in getattr(cfg, "properties", []) or []:
                dtype = getattr(prop, "data_type", None)
                dtype = getattr(dtype, "value", dtype)
                if isinstance(dtype, (list, tuple)):
                    dtype = dtype[0] if dtype else None
                if dtype is not None and str(dtype) not in self.PRIMITIVE_TYPES:
                    refs.add(prop.name)
                else:
                    props.add(prop.name)
            result = (props, refs)
        except Exception as exc:
            log.warning("Schéma illisible pour %s : %s", collection_name, exc)

        self._schema_cache[collection_name] = result
        return result

    def _existing_properties(self, collection_name: str, requested: list[str]) -> list[str]:
        """
        FR : Garde, parmi les propriétés demandées, celles qui existent réellement dans la collection
             (sinon toutes les propriétés existantes). Évite les erreurs si le schéma a évolué.
        EN : Keeps, among the requested properties, those that really exist in the collection
             (otherwise all existing properties). Avoids errors if the schema has changed.
        """
        schema = self._schema(collection_name)
        if not schema:
            return requested
        available = schema[0]
        return [n for n in requested if n in available] or sorted(available)

    def _build_return_references(self, collection_name: str) -> list[QueryReference] | None:
        """
        FR : Construit la liste des références à renvoyer (Page → Image, Article → Author, etc.) en ne
             gardant que celles et leurs propriétés qui existent dans le schéma réel.
        EN : Builds the list of references to return (Page → Image, Article → Author, etc.) keeping
             only those, and their properties, that exist in the real schema.
        """
        refs_spec = self.OUTGOING_REFS.get(collection_name)
        if not refs_spec:
            return None

        schema = self._schema(collection_name)
        known_refs = schema[1] if schema else None

        result: list[QueryReference] = []
        for link_on, target_col, props in refs_spec:
            if known_refs is not None and link_on not in known_refs:
                continue
            target_schema = self._schema(target_col)
            if target_schema:
                props = [p for p in props if p in target_schema[0]] or sorted(target_schema[0])
            result.append(QueryReference(link_on=link_on, return_properties=props or None))
        return result or None

    # ------------------------------------------------------------ enrichissement / enrichment
    @staticmethod
    def _extract_references(obj: Any) -> dict[str, list[dict[str, Any]]]:
        """
        FR : Transforme les références d'un objet Weaviate en dictionnaires Python, récursivement
             (clé = nom de la référence, valeur = liste des objets liés).
        EN : Converts a Weaviate object's references into Python dictionaries, recursively
             (key = reference name, value = list of linked objects).
        """
        extracted: dict[str, list[dict[str, Any]]] = {}
        refs = getattr(obj, "references", None)
        if not refs:
            return extracted

        for link_on, ref_return in (refs.items() if hasattr(refs, "items") else []):
            parsed_list = []
            for ref_obj in getattr(ref_return, "objects", None) or []:
                props = dict(getattr(ref_obj, "properties", None) or {})
                nested = PeriodicalSearch._extract_references(ref_obj)
                if nested:
                    props["_references"] = nested
                parsed_list.append(props)
            if parsed_list:
                extracted[link_on] = parsed_list
        return extracted

    def _enrich_properties(self, collection_name: str, obj: Any) -> dict[str, Any]:
        """
        FR : Retourne les propriétés d'un objet enrichies : références (clé « _references »), auteurs
             d'un Article repris de la collection Author si vides, et chemins/numéros (image_path,
             pdf_path, page_number, publication_year, issue_number) remontés depuis hasPage/hasIssue.
        EN : Returns an object's enriched properties: references (key "_references"), an Article's
             authors taken from the Author collection when empty, and paths/numbers (image_path,
             pdf_path, page_number, publication_year, issue_number) lifted from hasPage/hasIssue.
        """
        props = dict(getattr(obj, "properties", None) or {})
        refs = self._extract_references(obj)
        if refs:
            props["_references"] = refs

        if collection_name == "Article":
            names = [i.get("full_name") for i in refs.get("hasAuthor") or []
                     if isinstance(i, dict) and i.get("full_name")]
            if names and not props.get("author"):
                props["author"] = names

        for ref_key in ("hasPage", "hasIssue"):
            for ref_item in refs.get(ref_key) or []:
                if not isinstance(ref_item, dict):
                    continue
                for key in ("image_path", "pdf_path"):
                    if key not in props and ref_item.get(key):
                        props[key] = ref_item[key]
                for key in ("page_number", "publication_year", "issue_number"):
                    if key not in props and ref_item.get(key) is not None:
                        props[key] = ref_item[key]
        return props

    # ------------------------------------------------------------ requêtes / queries
    def _year_filter(self, collection_name: str, year_min: int | None, year_max: int | None):
        """
        FR : Filtre Weaviate « année min ≤ publication_year ≤ année max » (l'une des bornes peut manquer),
             uniquement si la collection possède cette propriété (ex. Issue). Retourne None sinon.
        EN : Weaviate filter "min year ≤ publication_year ≤ max year" (either bound may be missing),
             only if the collection has that property (e.g. Issue). Returns None otherwise.
        """
        schema = self._schema(collection_name)
        if (year_min is None and year_max is None) or not schema or "publication_year" not in schema[0]:
            return None
        prop = Filter.by_property("publication_year")
        filters = []
        if year_min is not None:
            filters.append(prop.greater_or_equal(year_min))
        if year_max is not None:
            filters.append(prop.less_or_equal(year_max))
        return filters[0] if len(filters) == 1 else Filter.all_of(filters)

    def _options(self, collection_name: str, year_min: int | None, year_max: int | None, limit: int,
                 with_metadata: bool) -> dict[str, Any]:
        """
        FR : Options communes aux requêtes : limite, propriétés existantes, filtre d'année, références
             et (si demandé) métadonnées de score/distance.
        EN : Options shared by queries: limit, existing properties, year filter, references and
             (if requested) score/distance metadata.
        """
        options: dict[str, Any] = {
            "limit": limit,
            "return_properties": self._existing_properties(collection_name, self.FIELDS[collection_name]),
        }
        if with_metadata:
            options["return_metadata"] = MetadataQuery(distance=True, score=True)
        year_filter = self._year_filter(collection_name, year_min, year_max)
        if year_filter is not None:
            options["filters"] = year_filter
        return_refs = self._build_return_references(collection_name)
        if return_refs:
            options["return_references"] = return_refs
        return options

    def _format(self, collection_name: str, objects) -> list[dict[str, Any]]:
        """
        FR : Convertit des objets Weaviate en dicts (uuid, collection, properties enrichies, distance, score).
        EN : Converts Weaviate objects into dicts (uuid, collection, enriched properties, distance, score).
        """
        formatted = []
        for obj in objects:
            meta = getattr(obj, "metadata", None)
            formatted.append({
                "uuid": str(obj.uuid),
                "collection": collection_name,
                "properties": self._enrich_properties(collection_name, obj),
                "distance": getattr(meta, "distance", None),
                "score": getattr(meta, "score", None),
            })
        return formatted

    def search(self, collection_name: str, text: str, *, year_min: int | None = None,
               year_max: int | None = None, limit: int = 10) -> list[dict[str, Any]]:
        """
        FR : Recherche HYBRIDE d'un texte dans une collection (mots-clés BM25 + sens BGE-M3, poids égaux
             alpha = 0.5). Retourne une liste de dicts (uuid, collection, properties, distance, score).
             Lève ValueError si un paramètre est invalide.
        EN : HYBRID search of a text in a collection (BM25 keywords + BGE-M3 meaning, equal weights
             alpha = 0.5). Returns a list of dicts (uuid, collection, properties, distance, score).
             Raises ValueError if a parameter is invalid.
        """
        if collection_name not in self.FIELDS:
            raise ValueError(f"Collection non supportée : {collection_name}")
        if limit < 1:
            raise ValueError("limit doit être au moins égal à 1")
        if not text or not text.strip():
            raise ValueError("Saisissez un texte à rechercher.")

        collection = self.client.collections.use(collection_name)
        result = collection.query.hybrid(
            query=text, vector=self.embed_text(text), alpha=self.ALPHA,
            **self._options(collection_name, year_min, year_max, limit, with_metadata=True),
        )
        return self._format(collection_name, result.objects)

    def browse(self, collection_name: str, *, year_min: int | None = None,
               year_max: int | None = None, limit: int = 10) -> list[dict[str, Any]]:
        """
        FR : Résultats BRUTS, sans texte : les `limit` premiers objets de la collection (filtrés par
             année si la collection le permet). Ni score ni distance.
        EN : RAW results, without text: the first `limit` objects of the collection (filtered by year
             when the collection supports it). No score or distance.
        """
        if collection_name not in self.FIELDS:
            raise ValueError(f"Collection non supportée : {collection_name}")
        if limit < 1:
            raise ValueError("limit doit être au moins égal à 1")

        collection = self.client.collections.use(collection_name)
        result = collection.query.fetch_objects(
            **self._options(collection_name, year_min, year_max, limit, with_metadata=False)
        )
        return self._format(collection_name, result.objects)
