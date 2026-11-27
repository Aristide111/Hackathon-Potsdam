# EcoMedia | Sommaires, articles et plongements

## Sources à rapprocher

| Série | Source vérifiée et suite proposée |
|---|---|
| CoEvolution Quarterly | Whole Earth Index comporte des listes structurées avec titres et pagination sur les numéros examinés. Commencer par un numéro déjà extrait localement et comparer à l'imprimé. [Exemple hiver 1974](https://wholeearth.info/p/coevolution-quarterly-winter-1974) |
| Whole Earth Review | Whole Earth Index donne également des entrées structurées sur les exemples examinés. Vérifier édition, numéro, saison et correspondance page PDF. [Exemple printemps 1991](https://wholeearth.info/p/whole-earth-review-spring-1991) |
| Whole Earth Catalog | L'archive fournit les scans. L'édition d'automne 1968 consultée affiche les pages numérisées. Vérifier les rubriques du catalogue sur les fac-similés. Une rubrique ou une notice peut être une meilleure unité qu'un article. [Exemple automne 1968](https://wholeearth.info/p/whole-earth-catalog-fall-1968) |
| Wechselwirkung | E-Periodica fournit au moins des objets au niveau de la contribution, avec revue, volume, fascicule et titre. Réconcilier leurs identifiants avec les 45 PDF locaux et vérifier la couverture de fascicules. [Exemple volume 1, fascicule 3](https://www.e-periodica.ch/cntmng?pid=wsw-001%3A1979%3A1%3A%3A345) |
| La Gueule ouverte | Les PDF des Archives Autonomies sont accessibles sur les exemples consultés, dont un sommaire imprimé. La page d'index a renvoyé un HTTP 429. La couverture et la structure de ses sommaires HTML restent à vérifier. [Index signalé](https://archivesautonomies.org/spip.php?rubrique553) · [Scan du numéro 96](https://archivesautonomies.org/IMG/pdf/ecologieradicale/lagueuleouverte/lagueuleouverte-n096.pdf) |

Le dossier local `corpus/toc_mistral/` contient cinq JSON nominatifs de CoEvolution Quarterly et des agrégats. Les résultats incluent titres, auteurs et débuts ou fins de page. Les numéros de page des entrées et les pages PDF du sommaire ont des fonctions distinctes. Les pages de fin et les attributions sont à vérifier.

## Traitement des sommaires

1. Rapprocher les index à partir de la série, du numéro ou de la saison, de la date, de la couverture et de quelques titres témoins. Conserver l'URL et l'identifiant externe, ainsi que l'empreinte du PDF local.
2. Repérer des pages candidates par les titres OCR en français, allemand et anglais et par les lignes terminées par un folio. Les indices numériques seuls sont limités aux dix premières pages. Contrôler aussi les pages de fin et les sommaires répartis entre plusieurs pages. Le script écrit des candidats avec les lignes sources. Un numéro dont l'OCR est partiel garde un état incomplet.
3. Distinguer les pages du sommaire, les folios imprimés et les pages PDF des articles. Caler le passage du folio au PDF sur plusieurs ancrages, avec plages distinctes si la pagination change ou qu'un scan manque.
4. Appareiller les titres du sommaire aux zones de titre du corps du numéro. Plusieurs textes peuvent débuter sur la même page, se poursuivre ailleurs, ou partager une rubrique. Conserver une liste ordonnée de zones et de pages, avec état candidat, aligné ou validé. Une fusion ne doit ni remplir mécaniquement une plage jusqu'au titre suivant, ni englober tout ce qui se trouve sur la page.
5. Le futur pivot `articles.jsonl` portera `article_id`, identité et empreinte PDF, titre, auteurs, type éditorial, folios, références du sommaire, fragments ordonnés et statut de validation. Les zones conserveront leurs identifiants indépendamment de la reconstruction des articles.

## Traitement des plongements

Le modèle proposé est BAAI BGE-M3, vecteurs denses normalisés de 1 024 dimensions, même révision pour l'index et les requêtes. Le moteur du RAG EcoMedia pourra importer les fichiers indépendamment de son stockage. [Fiche du modèle](https://huggingface.co/BAAI/bge-m3)

Le script lit les checkpoints OCR atomiques, garde titres, blocs et légendes transcrits et exporte `unites.jsonl` avec `id`, `texte`, niveau, langue et références aux plages de zones et de lignes. Les unités trop longues sont découpées. Le calcul vérifie la limite réelle en jetons et signale tout dépassement. Le calcul reprend la recette CC-IN2P3 de Recherche-SHS-RAG, avec une révision du modèle obligatoire. Le retour comprend `vecteurs.f32`, `ids.json` et le manifeste modèle. Les données de provenance restent dans `unites.jsonl`.

- Blocs disponibles dès que l'OCR est prêt. Les pages s'ajoutent via un fichier JSONL d'ordres validés avec `document_id`, `version_pdf`, `page_pdf` et `zone_ids`. L'unité page peut comprendre plusieurs segments provenance.
- Phrases à générer après validation d'un segmentateur multilingue et de la normalisation des césures. Elles servent d'abord aux surlignages.
- Articles à ajouter après validation des fragments constituants. Partager des fragments et des identifiants, avec un ou plusieurs vecteurs selon la longueur.

## Pilote à choisir avant soumission

- **A. Blocs, puis sommaires en parallèle.** Environ 1 000 à 2 000 unités de blocs issues des checkpoints locaux, envoyées en JSONL par rsync. Une V100, FP16, 20 minutes au plus. Sortie d'environ 4 à 8 Mio pour les vecteurs, plus identifiants et journaux. Mesurer débit, taille et résolution du passage vers la page.
- **B. Blocs et pages validées.** Même passage sur les blocs, plus un petit ensemble de pages ordonnées manuellement avec des requêtes annotées communes. Une V100, même plafond pour le lot de test. Comparer les résultats et le surlignage par niveau. Le travail de validation des pages et des requêtes précède le calcul.

Le plafond Slurm et la taille des sorties sont des estimations. Les durées et cartes restent à vérifier au lancement. Aucun calcul de vecteurs n’a été soumis pendant cette préparation.

## Premier contrôle local

Le sommaire de CoEvolution Quarterly, printemps 1974, numéro 1, se trouve à la page PDF 3 d'après le repère du fichier `1974_CoevolutionQuarterly_1_ocr_toc.md`. Il se présente comme un tableau de rubriques et de titres, avec un en-tête de revue et sans l'intitulé « Contents ». Une recherche par mot-clé seule l'aurait écarté. Le script importe donc aussi les repères des OCR de sommaire historiques et les distingue des candidats détectés par heuristique. Vérifier le fac-similé avant validation.

## Réutiliser l’alignement des illustrations

Le contrôle local de `metadata.csv` rattache les 70 654 notices à un nom de PDF unique dans `corpus/pdfs`, après normalisation Unicode du nom. Les notices couvrent les 490 PDF et 24 090 couples PDF/page distincts. La vérification a porté sur l'unicité des noms et le décompte des pages référencées. Le champ `page_number` est l'index physique PDF à partir de 1. Les coordonnées historiques décrivent un rendu à 300 dpi, avec origine en haut à gauche. Les UUID des illustrations sont à conserver.

Ce raccord constitue la base pour réunir illustrations, nouvelles zones et transcriptions sur des pages communes. Il reste à joindre chaque document à son empreinte actuelle et à vérifier la conversion des rectangles entre rendus Poppler et PyMuPDF avant tout appariement géométrique individuel. Pour les sommaires, il faut en plus relier le folio imprimé à l'index PDF. Un sommaire web peut utiliser l'une ou l'autre numérotation. Conserver cette distinction dans le futur pivot des articles.

Le fichier `illustrations-pages.jsonl` matérialise le raccord aux empreintes du manifeste de production. Il conserve l'UUID, l'identité et la version du PDF, l'index de page, le nom de l'image, le repère historique, les rectangles de l'illustration et de sa légende et le texte de légende disponible. L'export vérifie l'unicité des UUID, la concordance du nombre de pages et les bornes de chaque index. Les boîtes sont celles du rendu historique.
