"""
FR : Pont entre les résultats EcoMedia (vecteurs) et la collection Image de Weaviate (métadonnées),
     plus la recherche par mots-clés (BM25) sur les images et leurs légendes.
EN : Bridge between EcoMedia results (vectors) and Weaviate's Image collection (metadata),
     plus keyword (BM25) search on images and their captions.
"""
import logging

from weaviate.classes.query import Filter, MetadataQuery, QueryReference

log = logging.getLogger(__name__)


class SiglipIndex:
    """
    FR : Accès en lecture seule aux collections Image et Caption.
    EN : Read-only access to the Image and Caption collections.
    """

    IMAGE_PROPERTIES = [
        "tag", "topic", "image_path",
        "bbox_x1", "bbox_x2", "bbox_y1", "bbox_y2",
        "image_height", "image_width", "dpi",
    ]

    def __init__(self, client):
        """
        FR : Récupère les handles des collections Image et Caption.
        EN : Gets the handles of the Image and Caption collections.
        """
        self.client = client
        self.images = client.collections.use("Image")
        self.captions = client.collections.use("Caption")

    def _format_object(self, obj, score=None):
        """
        FR : Convertit un objet Image Weaviate en dict {uuid, properties, score}. Les légendes liées
             (hasCaption) sont fusionnées dans « caption_text ». Sans score fourni, utilise le score
             Weaviate ou 1 - distance.
        EN : Converts a Weaviate Image object into a dict {uuid, properties, score}. Linked captions
             (hasCaption) are merged into "caption_text". Without a given score, uses the Weaviate
             score or 1 - distance.
        """
        properties = dict(obj.properties or {})

        references = getattr(obj, "references", None) or {}
        caption_reference = references.get("hasCaption")
        texts = []
        if caption_reference:
            for caption in caption_reference.objects or []:
                text = (caption.properties or {}).get("caption_text")
                if text:
                    texts.append(text)
        if texts:
            properties["caption_text"] = " / ".join(texts)

        metadata = getattr(obj, "metadata", None)
        if score is None and metadata is not None:
            score = getattr(metadata, "score", None)
            if score is None and getattr(metadata, "distance", None) is not None:
                score = 1.0 - float(metadata.distance)

        return {"uuid": str(obj.uuid), "properties": properties, "score": score}

    @staticmethod
    def _references():
        """
        FR : Référence à demander avec chaque image : sa légende (hasCaption).
        EN : Reference to request with each image: its caption (hasCaption).
        """
        return [QueryReference(link_on="hasCaption", return_properties=["caption_text"])]

    @staticmethod
    def _candidate_paths(image_id):
        """
        FR : Chemins Weaviate possibles pour un identifiant EcoMedia : « images/<id> » tel quel et
             en minuscules (les casses diffèrent parfois entre catalogue et Weaviate).
        EN : Possible Weaviate paths for an EcoMedia identifier: "images/<id>" as is and
             lower-cased (case sometimes differs between catalogue and Weaviate).
        """
        cleaned = str(image_id).strip().lstrip("/")
        if cleaned.startswith("images/"):
            cleaned = cleaned[len("images/"):]
        return list(dict.fromkeys([f"images/{cleaned}", f"images/{cleaned.lower()}"]))

    def fetch_ecomedia_results(self, ranked_results, limit=12):
        """
        FR : Transforme les `limit` premiers résultats EcoMedia en résultats affichables. EcoMedia est
             la source principale : une correspondance Weaviate (même image_path) ajoute des
             métadonnées (tag, topic, légende…), mais son absence ne supprime jamais le résultat.
             Aucun filtre topic/tag n'est appliqué ici : ces champs manquent pour beaucoup d'images.
             Les requêtes Weaviate (par paquets de 100) ne portent que sur les images affichées.
        EN : Turns the first `limit` EcoMedia results into displayable results. EcoMedia is the main
             source: a Weaviate match (same image_path) adds metadata (tag, topic, caption…), but a
             missing match never removes the result. No topic/tag filter is applied here: those
             fields are missing for many images. Weaviate queries (in batches of 100) only concern the
             displayed images.
        """
        ranked_results = (ranked_results or [])[:limit]
        if not ranked_results:
            return []

        paths_by_id, all_paths = {}, []
        for item in ranked_results:
            if item.get("id") is None:
                continue
            image_id = str(item["id"])
            paths_by_id[image_id] = self._candidate_paths(image_id)
            all_paths.extend(paths_by_id[image_id])
        all_paths = list(dict.fromkeys(all_paths))

        by_path, by_lower_path = {}, {}
        # FR : requêtes par paquets de 100 chemins (jusqu'à 500 résultats affichés)
        # EN : queries in batches of 100 paths (up to 500 displayed results)
        for start in range(0, len(all_paths), 100):
            batch = all_paths[start:start + 100]
            try:
                response = self.images.query.fetch_objects(
                    filters=Filter.any_of([Filter.by_property("image_path").equal(p) for p in batch]),
                    limit=len(batch) * 2,
                    return_properties=self.IMAGE_PROPERTIES,
                    return_references=self._references(),
                    return_metadata=MetadataQuery(score=True),
                )
                for obj in response.objects:
                    path = (obj.properties or {}).get("image_path")
                    if path and path not in by_path:
                        by_path[path] = obj
                        by_lower_path.setdefault(path.casefold(), obj)
            except Exception as exc:
                log.warning("Enrichissement Weaviate indisponible : %s: %s", type(exc).__name__, exc)

        results = []
        for eco in ranked_results:
            if eco.get("id") is None:
                continue
            image_id = str(eco["id"])

            matched = None
            for candidate in paths_by_id.get(image_id, []):
                matched = by_path.get(candidate) or by_lower_path.get(candidate.casefold())
                if matched is not None:
                    break

            if matched is not None:
                result = self._format_object(matched, score=eco.get("score"))
            else:
                # FR : identifiant stable pour la fusion avec BM25 / EN : stable id for BM25 merging
                result = {"uuid": f"ecomedia:{image_id}", "properties": {}, "score": eco.get("score")}

            properties = result["properties"]
            # FR : les métadonnées du catalogue EcoMedia sont prioritaires.
            # EN : EcoMedia catalogue metadata takes precedence.
            properties.update({
                "ecomedia_id": image_id,
                "periodical": eco.get("periodical"),
                "year": eco.get("year"),
                "issue": eco.get("issue"),
                "page": eco.get("page"),
                "source": eco.get("source"),
                "source_url": eco.get("source_url"),
                "thumbnail_url": eco.get("thumbnail_url"),
            })
            if eco.get("caption") and not properties.get("caption_text"):
                properties["caption_text"] = eco["caption"]
            results.append(result)

        return results

    def search_text_bm25(self, text, limit=12, substrings=False):
        """
        FR : Recherche par mots-clés (BM25) dans les images (tag, topic, image_path) et leurs légendes.
             Avec `substrings=True` (requêtes très courtes, ou
             aucun résultat vectoriel), ne garde que les résultats contenant littéralement le texte.
             Les images trouvées via leur légende sont récupérées en UNE requête. Résultats dédoublonnés.
        EN : Keyword (BM25) search in images (tag, topic, image_path) and their captions. With
             `substrings=True` (very short queries, or no vector
             result), keeps only results literally containing the text. Images found through their
             caption are fetched in ONE query. Results are de-duplicated.
        """
        if not text or not text.strip():
            return []

        response = self.images.query.bm25(
            query=text,
            query_properties=["tag", "topic", "image_path"],
            limit=limit,
            return_properties=self.IMAGE_PROPERTIES,
            return_references=self._references(),
            return_metadata=MetadataQuery(score=True),
        )
        results = [self._format_object(obj) for obj in response.objects]

        caption_response = self.captions.query.bm25(
            query=text,
            query_properties=["caption_text"],
            limit=limit,
            return_properties=["caption_text"],
            return_metadata=MetadataQuery(score=True),
        )
        caption_ids = [c.uuid for c in caption_response.objects]
        if caption_ids:
            try:
                by_caption = self.images.query.fetch_objects(
                    filters=Filter.by_ref("hasCaption").by_id().contains_any(caption_ids),
                    limit=limit,
                    return_properties=self.IMAGE_PROPERTIES,
                    return_references=self._references(),
                    return_metadata=MetadataQuery(score=True),
                )
                results.extend(self._format_object(obj) for obj in by_caption.objects)
            except Exception as exc:
                log.warning("Recherche par légende impossible : %s: %s", type(exc).__name__, exc)

        if substrings:
            needle = text.casefold()
            results = [
                r for r in results
                if any(needle in str(v).casefold() for v in (
                    r["properties"].get("tag"), r["properties"].get("topic"),
                    r["properties"].get("image_path"), r["properties"].get("caption_text"),
                ) if v)
            ]

        unique, seen = [], set()
        for result in results:
            if result["uuid"] not in seen:
                seen.add(result["uuid"])
                unique.append(result)
        return unique[:limit]
