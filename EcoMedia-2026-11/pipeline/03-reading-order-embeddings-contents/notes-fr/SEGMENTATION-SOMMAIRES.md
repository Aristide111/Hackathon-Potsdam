# EcoMedia | Folios partagés et séparateurs de sommaire

Un folio délimite un groupe de destinations dans le sommaire. Les points et carrés entre intitulés peuvent délimiter plusieurs unités éditoriales à la même adresse. Il faut conserver à la fois la rangée du sommaire et les subdivisions attestées dans le corps du numéro.

## Contrôles sur quatre pages du corps

- **CoEvolution Quarterly, printemps 1974, folio 5, page PDF 7.** « Home Remedies » est le titre de l'ensemble, sous la rubrique « Apocalypse Juggernaut, hello. ». La page distingue notamment « Food », « Gasoline », « Thermograte », « Home heating and cooling » et « Pump Flashlights? » par des titres propres. Les cinq sous-entrées peuvent être recherchées séparément en conservant le lien au dossier « Home Remedies ». « Pump Flashlights? » se termine par la signature de Bill Coperthwaite.
- **Printemps 1974, folio 7, page PDF 9.** Sous « Understanding Wholesome », « Editorial reprinted with permission » apparaît dans un encadré. « Message from Higher Intelligence » commence en dessous. Le même folio renvoie ici à deux contributions distinctes sous un titre commun.
- **Printemps 1976, folio 6, page PDF 8.** La rangée « Ken Kesey ▪ Russell Schweickart ▪ Lewis Mumford » correspond à trois interventions distinctes sous leurs noms, dans deux colonnes. La contribution de Mumford est manuscrite.
- **Printemps 1976, folio 10, page PDF 12.** Wilson Clark, « Space for peace », E. F. Schumacher et Stephanie Mills ont des zones distinctes. Barry Hughes signe « Space for peace ». Cette signature dans le corps de page doit être rattachée à cette seule notice.

Les folios imprimés ont été lus sur les quatre images. Le décalage local y est de +2. Sa validité sur d'autres pages ou d'autres numéros demande des points de contrôle.

## Règle de traitement à tester

1. Créer une rangée de sommaire avec son folio ou sa plage, sa rubrique et ses lignes sources.
2. Proposer une sous-entrée par segment séparé par un marqueur visible. Conserver ensemble les fragments dont la ponctuation ou la mise en page montre une continuation. Les points d'abréviation et de fin de phrase demandent un traitement séparé.
3. Vérifier les subdivisions sur les pages du corps en recherchant titres, signatures et limites spatiales. Ajouter le type éditorial constaté et figer les zones propres à chaque unité. Conserver le groupe parent pour les dossiers et les séries de réponses.
4. Garder un statut candidat lorsqu'un segment ne trouve pas de zone fiable. Une entrée peut couvrir plusieurs zones et plusieurs pages. Plusieurs entrées peuvent légitimement pointer vers la même page.

Pour la recherche, la page ou le dossier restitue le contexte, tandis que les sous-entrées et les contributions permettent le surlignage au bon endroit. Les quatre contrôles ne constituent pas une mesure de précision du pipeline.

## Résultat du test CoEvolution Quarterly

Qwen 3.8 via ILaaS a reçu le scan, l'OCR avec ses coordonnées et la rangée du sommaire pour les quatre pages. Il restitue 5, 2, 3 et 4 unités, soit 14 sur 14 libellés de contrôle après normalisation. Toutes citent des lignes du pivot OCR et aucun identifiant cité n'est inconnu. Bill Coperthwaite et Barry Hughes sont rattachés aux deux notices signées qui ont été vues sur les scans. L'attribution « C.S. L » proposée pour « Message from Higher Intelligence » demande un contrôle des signes imprimés. Les lignes citées fournissent des points d'ancrage et les limites complètes de chaque contribution restent à vérifier.

Voir `pilote-qwen/Subdivisions EcoMedia.html` pour les quatre fac-similés et les résultats en fiches, `subdivisions-test.jsonl` pour les propositions sourcées et `subdivisions-controle.csv` pour le contrôle des libellés. L'échantillon est choisi et limité. Il teste la règle propre à CoEvolution Quarterly. Les autres revues doivent avoir leurs profils de folios, de séparateurs et de hiérarchie, établis sur des fac-similés témoins.

## Extension à six numéros

Relevé du 25 novembre 2026. Le layout local couvre les 41 PDF et 6 296 pages de CoEvolution Quarterly. L'OCR Apple Vision couvre six numéros complets, soit 862 pages. Numéros disponibles : 1974 n° 1 (100), 1976 n° 1 (150), 1978 n° 1 (158), 1980 n° 1 (154), 1982 n° 2 (150), 1984 n° 3 (150).

- A. Élargir le seul test des folios partagés. Choisir quatre rangées par numéro dans les sommaires disponibles, soit jusqu'à 24 scans de pages du corps accompagnés de l'OCR et de la rangée correspondante. Vérifier sur le scan les libellés, signatures, faux découpage et zones sources. Un à deux dossiers multi-pages peuvent remplacer des cas à page unique.
- B. Tester la chaîne complète sur les six numéros. Jusqu'à huit pages candidates par numéro pour repérer les sommaires, puis jusqu'à deux extractions par numéro et quatre contrôles de folios partagés. Plafond de 84 appels, hors reprises. Mesurer séparément le rappel des pages de sommaire, l'extraction des rangées et le rattachement au corps du numéro.

Les deux variantes utilisent scan et texte OCR dans la même requête Qwen. La durée dépend du lot et du débit ILaaS. Le résultat revient dans les pivots locaux et une visionneuse statique. Aucun lot élargi n'est lancé à ce stade.

## Pilote A exécuté sur 24 cas

Quatre rangées par numéro pour les six numéros entièrement OCRisés, de 1974 à 1984. Les pages de sommaire de chaque numéro ont été lues sur les scans. Les pages du corps ont été repérées à partir des titres OCR, avec vérification visuelle de plusieurs décalages et écarts. Les 24 requêtes Qwen 3.8 ont transmis scan, OCR positionné et rangée. Aucune erreur d'appel. Le résultat contient 91 propositions. Chacune a au moins une référence OCR résolue, sans identifiant inconnu. Cette mesure atteste la résolution des références, sans vérifier leur pertinence pour chaque titre.

La comparaison stricte retrouve 62 des 65 libellés attendus, après normalisation de la casse et de la ponctuation. Deux écarts correspondent à des variantes lues sur la page, « Home heating and cooling » et « Earth Flyby », ce dernier avec Stewart Brand en champ auteur. Le troisième est une différence de niveau : « The Editor's Own Jelly » est le titre de la rubrique au folio 45 du printemps 1974. Le modèle a produit « Two Cybernetic Frontiers », la notice à l'intérieur. Les propositions supplémentaires incluent des notices présentes sur la page ainsi que des doublons ou variantes. Aucun taux de précision n'a été calculé. Au folio 92 de 1978, le modèle sépare encore certains comptes rendus de leur fiche bibliographique. Il faut relier ces deux objets, en distinguant leur auteur ou signataire et l'auteur de l'ouvrage recensé.

### Raccord des pages à l'index des images

Le CSV historique indexe quatre images de ce numéro de 1978 à la page PDF 98. Il conserve l'index physique dans `page_number`, sans champ de folio imprimé. Le folio 92 est lisible en bas du scan de cette page. La contribution du contrôle est de valider la paire folio imprimé 92 et page PDF 98, puis de la raccorder à l'ancre utilisée par les images. Pour le même numéro, le folio 29 est à la page PDF 29. Le décalage doit être validé par plage. Un pivot de concordance doit conserver folio, index PDF, empreinte et provenance de la vérification.

Le manifeste `cas-elargis.tsv`, les sorties par cas et le CSV de comparaison sont dans le dossier du projet. La visionneuse `pilote-qwen/Subdivisions EcoMedia - test elargi.html` affiche les 24 scans et les propositions. La règle testée reste propre à CoEvolution Quarterly. L'échantillon est ciblé et ne mesure pas un rappel global.

## Pipeline à deux passes avec registre de pagination

Le premier registre `concordance-folios-pdf.jsonl` contient neuf correspondances lues sur les scans. Clé de version : `document_id + version_pdf`. Chaque correspondance lie un folio et un index PDF et donne le nombre d'illustrations historiques sur la même page physique. Préserver la provenance et le statut des prochains ancrages.

Construire la concordance sur le numéro entier. Réutiliser la séquence des pages PDF des pivots layout, images et OCR. Chercher les chiffres en marge par géométrie et OCR, puis vérifier les ruptures par rapprochement des titres entre le sommaire et le corps du numéro. Représenter les décalages par plages bornées par plusieurs ancrages indépendants. Garder les couvertures, inserts, lacunes et folios répétés comme exceptions explicites. Une plage ou un ancrage contradictoire reste candidat. En 1978, les paires 29→29 et 92→98 imposent au moins une rupture à localiser.

**Passe 1, sommaire.** Donner à Qwen l'image et le texte OCR positionné, avec le profil de la revue. Les listes historiques et en ligne proposent des titres et folios à comparer au scan. Produire des rubriques, rangées et segments séparés par des puces. Attribuer une identité stable à chaque entrée et garder le folio imprimé, les signatures visibles et les lignes de preuve. Les subdivisions restent candidates à ce stade. Une notice de sommaire peut regrouper plusieurs unités au même folio.

**Passe 2, corps du numéro.** Résoudre les folios vers les pages candidates. Chercher localement les titres et les signatures dans les zones OCR et n'envoyer à Qwen que les pages ou découpes nécessaires. Fournir scan, OCR positionné, rangée de sommaire et correspondance de pagination. Vérifier les frontières sur la page et dans ses voisines lorsque le texte se poursuit. Enregistrer les zones ordonnées et les rôles distincts d'auteur de contribution, signataire de compte rendu, auteur d'ouvrage recensé ou personne citée. Relier la fiche bibliographique au compte rendu pour éviter de les compter comme deux contributions indépendantes.

Un contrôleur déterministe vérifie les identifiants, les types, les relations parent-enfant et la cohérence de la pagination. Les statuts distinguent une entrée repérée au sommaire, localisée dans le corps et validée sur son étendue. Un seul titre trouvé ne valide pas les limites d'un article. La règle des séparateurs actuelle est propre à CoEvolution Quarterly. Pour chaque autre revue, établir les règles à partir de quelques numéros témoins.

Mesurer séparément la couverture des folios, la fidélité des entrées au sommaire, la justesse des rôles et la qualité des frontières. Comparer les erreurs avant et après la passe corps. Les plongements par bloc peuvent avancer indépendamment. Les unités article ou dossier seront calculées sur les fragments validés.

## Premier test de bout en bout

Entrée fournie : folio 92 et page du sommaire du printemps 1978. La page cible a été tenue hors entrée. Qwen a extrait les quatre titres sous Community. Une recherche exacte normalisée sur l'OCR du numéro, hors pages de sommaire, a retrouvé la page PDF 98, seule avec les quatre titres. Aucun décalage connu ni raccord image n'a été utilisé pour la sélection. La seconde requête avec le scan et l'OCR de la page retrouvée a confirmé le folio imprimé et produit quatre notices, en reliant pour chacune le compte rendu et la fiche bibliographique. Michael Phillips et Joanne Manning Anderson, ainsi que Linda Williams et Michael Doyle avec David Straus, ont des rôles distincts. L'attribution de Firehouse Magazine Associates à un champ auteur demande plutôt un rôle d'organisme de publication. Les lignes citées existent, mais la preuve de fiche cite souvent son titre et gagnerait à inclure explicitement le nom associé. Les limites sont proposées en texte. La validation des polygones complets et des continuations reste à faire.

Voir `pilote-qwen/Test de bout en bout - folio 92.html` et `pilote-qwen/test-bout-en-bout-1978-92.json`.
