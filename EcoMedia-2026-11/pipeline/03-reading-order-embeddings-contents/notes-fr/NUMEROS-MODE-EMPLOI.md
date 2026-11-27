# EcoMedia | Traitement d’un numéro complet

## Test lancé

CoEvolution Quarterly printemps 1978, n° 17, PDF local `1978_CoevolutionQuarterly_1.pdf`, 158 pages entièrement OCRisées. Le premier passage traite les pages de sommaire PDF 2 et 3. Le second examine les 158 pages, y compris les pages non annoncées au sommaire. Chaque requête comporte le fac-similé et le texte OCR avec ses coordonnées. Le lancement utilise quatre requêtes simultanées, 160 appels prévus hors reprises, avec récupération des pages manquantes à la relance.

Le raccord des titres OCR fournit jusqu'à trois pages candidates par rangée de sommaire. La passe du corps vérifie la présence d'unités visibles et les continuations. La fusion interpages et les frontières exactes des articles restent à établir à partir de ces résultats. Les unités produites à ce stade sont des fragments de page. Le repère OCR et la page PDF sont conservés pour chaque unité.

## Champ de genre

La valeur est propre et indexable. Exemples : `compte_rendu`, `chronique`, `editorial`, `entretien`, `lettre`, `notice`, `publicite`, `article`. Une valeur indécidable reste `null`. Toute mention de genre imprimée est séparée dans `genre_imprime`. Le caractère généré du premier champ et le modèle sont décrits dans le manifeste du numéro, en dehors de la notation.

## Livrables et extension

- `numeros/<nom>/manifeste.json` indique le nombre de pages publiées, le vocabulaire et les champs générés.
- `sommaire-candidats.jsonl`, `unites.jsonl` et `folios-candidats.jsonl` sont les pivots. Le dernier contient des lectures candidates de folio et demande validation pour servir de registre.
- `Numéro EcoMedia.html` permet d'ouvrir le sommaire et de parcourir les pages avec un filtre par genre. Il se régénère avec la commande d'actualisation.
- `NUMEROS.log` donne une ligne par page traitée. Les réponses et preuves indépendantes sont stockées dans `sommaire/` et `corps/`.
- `couverture-numeros.jsonl` donne le relevé d'éligibilité des 490 PDF. Le script exige un OCR intégral du numéro et garde les pages acquises à la relance.
- La commande accepte le nom d'un autre PDF et `--toc` avec les pages du sommaire. Les instructions courantes sont adaptées à CoEvolution Quarterly. Pour les autres séries, vérifier un profil de mise en page et les règles de lecture des sommaires avant envoi en série.

## Extension préparée pour CoEvolution Quarterly

Le numéro de 1978 continue. À 101 checkpoints, il avait produit 174 fragments, dont trois sans ligne OCR et aucun identifiant de ligne inconnu. Sa page PDF 98 donne quatre fragments de genre `compte_rendu`, avec signatures et auteurs recensés dans des champs distincts. Les fragments restent à vérifier et à fusionner à l'échelle de chaque texte.

Le relevé courant compte 35 numéros de CoEvolution Quarterly intégralement OCRisés. Cinq autres disposent déjà de pages de sommaire relevées sur fac-similé. Deux périmètres sont proposés dans `Lancer le lot CoEvolution.command`.

- A. Deux nouveaux numéros, 1974 n° 1 et 1976 n° 1. 250 pages du corps, 3 pages de sommaire, soit 253 requêtes prévues, hors reprises.
- B. Les cinq numéros prêts, en ajoutant 1980 n° 1, 1982 n° 2 et 1984 n° 3. 704 pages du corps et 9 pages de sommaire, soit 713 requêtes prévues, hors reprises.

Les numéros sont traités l'un après l'autre, quatre requêtes simultanées par numéro. Le pilote suggère environ 20 à 30 minutes pour A ou environ une heure pour B, selon le débit. Mesurer les taux de reprise, d'unités sans ancrage et de genres discutables avant de généraliser. Aucun nouveau numéro soumis lors de la préparation de ce lanceur.

Le lot B a été lancé par `Lancer le lot B CoEvolution.command` dans Terminal. La première vague traite 1974, 1976 et 1980 ensemble, avec quatre requêtes au plus par numéro (douze au total). La deuxième traite 1982 et 1984 ensemble (huit). Cette limite est propre au lot B. Le numéro 1978 peut tourner séparément. Chaque journal est dans `journaux/`. Les réponses déjà enregistrées sont reprises si la commande est relancée.

Correction du sommaire de 1974 : le JSON brut est conservé. La visionneuse et les reprises privilégient la version `0003.corrige.json` issue du test multimodal ciblé, liée aux identifiants OCR d'origine. Le recalcul des correspondances cherche les sous-titres séparés par des puces. Il ajoute des projections de folio signalées comme candidates dans la seule plage appuyée par les folios vérifiés. Les nouveaux sommaires sont rejetés si aucun folio est exploitable ou si leurs preuves OCR ne se résolvent pas. Les jobs déjà lancés ont gardé leurs instructions initiales. Le raccord recalculé est disponible séparément de leurs réponses par page.

## File de traitement par numéro

`python3 file_numeros.py` rafraîchit localement `file-numeros.jsonl`. Il vérifie la présence de toutes les pages OCR pour la même empreinte et distingue les numéros à traiter, ceux dont les pages de sommaire restent à repérer et ceux qui tournent déjà. Aucun document n'est envoyé sans le paramètre `--execute`. Ajouter `--watch` pour réexaminer l'arrivée de l'OCR toutes les deux minutes. Le mode d'exécution par défaut ne traite que les pages de sommaire déjà repérées. `--corps` ajoute ensuite le corps d'un numéro. `--limit` borne le nombre de nouveaux numéros dans la session. Le script ne sollicite le service que pour CoEvolution Quarterly. Les notices sans repère de sommaire restent en attente de détection. La détection automatique en amont et les profils des autres séries demandent encore une validation.

## Chaîne CoEvolution complète

`Enchainer CoEvolution.command` attend la fin du lot B, rafraîchit l'inventaire et traite les numéros OCR complets qui restent, en donnant la priorité aux sommaires repérés. Pour les autres, Qwen examine les huit premières pages et la dernière page du PDF, avec scan et OCR. Les décisions positives doivent citer des lignes connues. Un numéro sans sommaire exploitable est signalé, puis la chaîne passe au suivant. Les traitements de numéros se succèdent, avec jusqu'à huit requêtes simultanées par numéro. La chaîne conserve les checkpoints et réexamine les échecs si elle est relancée. Le journal global est `CHAINE-COEVOLUTION.log`, les journaux unitaires sont dans `journaux/`. Le repérage automatique ne couvre pas forcément un sommaire situé plus loin dans le PDF.

Les rangées où la référence donnée par Qwen est absente ou inconnue sont recoupées localement avec les titres OCR sur la page du sommaire. Si ce recoupement échoue, elles sont mises à part dans `sommaire/*.a-verifier.json`. Les autres rangées peuvent être traitées. Un sommaire sans folio exploitable reste bloqué. Cette correction a été ajoutée pendant le lot après les erreurs sur 1982 et 1984.

## Profils vérifiés sur fac-similé

Les trois CoEvolution Quarterly 1974 mis en attente présentent des sommaires. Pour les n°2 et 4, les pages PDF 4 et 5 se suivent et les destinations sont des folios de fin. Pour le n°3, PDF 3, chaque contribution peut courir sur plusieurs lignes et le folio est relié au titre par des pointillés. Des consignes dédiées et les pages exactes ont été installées dans `profils-sommaires.json`. Les trois sommaires sont repris sans relancer les pages du corps dans cette passe de correction.

La Gueule ouverte présente déjà deux formats vérifiés sur scan. Le n°1, PDF 3, comporte un sommaire à trois colonnes, titre, folio et signature. Garder les signatures telles qu'imprimées et gérer une adresse textuelle comme « 49 et suivantes ». Le n°96, PDF 1, annonce quatre articles dans un encadré de couverture. Ce sommaire est partiel et les autres articles doivent être décelés dans le corps. La page PDF 2 du n°64 est une page d'articles et dessins, utile comme contre-exemple pour le détecteur. Les deux profils positifs sont préparés. Le pilote de cette revue n'a pas encore été envoyé à ILaaS. Prévoir un test de quelques numéros de périodes différentes avant de lancer une série.

## Profils des autres périodiques

Les règles communes à chaque série sont dans `profils-revues.json`. Les pages et exceptions propres à une édition sont dans `profils-sommaires.json`. Le traitement combine les deux pour le sommaire et emploie le profil du périodique pour le corps.

- Wechselwirkung. Novembre 1987, n° 35, PDF 2–3, « In diesem Heft » se trouve à droite en p. 2 et continue à gauche en p. 3, à côté de l'éditorial. Les n° 0 et 1 de 1979 n'ont pas de sommaire visible dans les six premières pages contrôlées. Chercher plus loin et rapprocher les notices E-Periodica du bon fascicule.
- Whole Earth Catalog. Automne 1968, PDF 3, le sommaire thématique présente des titres sans folios attribués. Janvier 1970, PDF 3, le sommaire est paginé; les corrections d'une autre édition apparaissent ensuite. L'exception de validation des folios est limitée au sommaire de 1968 vérifié. Les notices et les rubriques sont des unités adaptées au catalogue.
- Whole Earth Review. N° 44, PDF 4–5, distingue Features, Departments/Reviews et un supplément logiciel. Les folios ouvrent les entrées dans chaque colonne. Préserver la signature et l'accroche et confirmer les subdivisions dans le corps.

Les planches des six contrôles visuels sont dans `facsimiles-profils/`. Les nouveaux profils ont été validés le 25 novembre au soir par un pilote `--sommaire-seul` sur les 6 numéros profilés, suivi d'une inspection visuelle des exclusions et d'une revalidation locale (`1972_LaGueuleOuverte_1` : 17 entrées, `1976_LaGueuleOuverte_96` : 4, `1987_4` : 16 après retest p. 3, `1968_WholeEarthCatalog` : 7, `1970_WholeEarthCatalog_1` : 12, `1985_WholeEarthReview_1` : 61).

Correctifs de robustesse intégrés dans `traiter_numero.py` : acceptation d'un tableau JSON en réponse de `stage()`, rattrapage OCR `recover_ocr_lines()` pour les titres courts (≥ 4 caractères) et multi-lignes, et précision des rubriques paginées de *Wechselwirkung* dans `profils-revues.json`. Les profils `1975_CoevolutionQuarterly_2.pdf` et `1975_CoevolutionQuarterly_3.pdf` ont également été ajoutés dans `profils-sommaires.json`.

La commande `Enchainer autres revues sommaires.command` (`enchainement_autres_revues.py`, journal `CHAINE-AUTRES-REVUES.log`) enchaîne automatiquement le mode `--sommaire-seul` sur les quatre autres revues (*Wechselwirkung* → *Whole Earth Catalog* → *Whole Earth Review* → *La Gueule ouverte*) dès la fin de la chaîne et de la reprise *CoEvolution Quarterly*, en actualisant l'inventaire OCR (`file_numeros.py`) avant chaque revue.
