# Extracteur d'illustrations de magazines PDF

Pipeline Python pour extraire automatiquement les illustrations de PDFs de magazines/périodiques en utilisant **DocLayout-YOLO** (modèle YOLO pré-entraîné sur DocStructBench/DocLayNet pour l'analyse de mise en page).

## Fonctionnalités

- Conversion PDF → images haute résolution (via poppler)
- Détection des illustrations par DocLayout-YOLO (basé sur YOLOv10, spécialisé documents)
- Distinction fiable entre figures/photos et blocs de texte grâce aux classes DocLayNet
- Extraction et sauvegarde des illustrations en JPEG (qualité 95)
- Métadonnées complètes en CSV et JSON (source, page, coordonnées, dimensions, scores)
- Parsing automatique des métadonnées depuis les noms de fichiers et dossiers
- Pages annotées avec bounding boxes colorées par classe pour vérification visuelle
- Organisation cohérente des fichiers pour traitements ultérieurs (PixPlot, CLIP, vectorisation)

## Installation

```bash
# 1. Créer l'environnement conda
conda env create -f environment.yml
conda activate pdf-illustrations

# 2. C'est tout ! Le modèle se télécharge automatiquement au premier lancement.
```

### Installation manuelle (sans conda)

```bash
# Poppler doit être installé séparément :
# macOS : brew install poppler
# Ubuntu : sudo apt-get install poppler-utils

pip install torch torchvision
pip install doclayout-yolo huggingface_hub pdf2image opencv-python pillow
```

## Utilisation

```bash
# Traitement basique
python extract_illustrations.py --input_dir ./pdfs --output_dir ./output

# Avec seuil de confiance ajusté
python extract_illustrations.py --input_dir ./pdfs --output_dir ./output \
    --score_threshold 0.3

# Résolution plus basse (plus rapide)
python extract_illustrations.py --input_dir ./pdfs --output_dir ./output --dpi 200

# Extraire aussi les légendes
python extract_illustrations.py --input_dir ./pdfs --output_dir ./output \
    --extract_classes figure figure_caption

# Sans pages debug
python extract_illustrations.py --input_dir ./pdfs --output_dir ./output --no_debug
```

## Classes détectées (DocStructBench)

| Classe | Description | Extrait par défaut |
|--------|------------|--------------------|
| `figure` | Photo, illustration, graphique | Oui |
| `figure_caption` | Légende d'une figure | Non (activable) |
| `title` | Titre | Non |
| `plain text` | Paragraphe de texte | Non |
| `table` | Tableau | Non |
| `table_caption` | Légende de tableau | Non |
| `isolate_formula` | Formule mathématique | Non |
| `abandon` | Éléments à ignorer | Non |

## Conventions de nommage des PDFs

Le script parse automatiquement les métadonnées depuis les chemins :

| Fichier | Dossier parent | Résultat |
|---------|---------------|----------|
| `1984_CoevolutionQuarterly_3.pdf` | (quelconque) | titre=Coevolution Quarterly, année=1984, n°=3 |
| `1987_4.pdf` | `MonMagazine/` | titre=MonMagazine, année=1987, n°=4 |
| `1990_RevueArt.pdf` | (quelconque) | titre=RevueArt, année=1990 |

## Structure de sortie

```
output/
├── illustrations/           # Images extraites, organisées par revue
│   ├── coevolution-quarterly/
│   │   ├── coevolution-quarterly_1984_n3_p001_01.jpg
│   │   ├── coevolution-quarterly_1984_n3_p001_02.jpg
│   │   └── ...
│   └── mon-magazine/
│       └── ...
├── debug/                   # Pages annotées (toutes classes colorées)
│   ├── coevolution-quarterly/
│   │   ├── coevolution-quarterly_p001_debug.jpg
│   │   └── ...
│   └── ...
├── metadata.csv             # Métadonnées tabulaires
└── metadata.json            # Métadonnées structurées
```

## Métadonnées exportées

Chaque illustration possède les champs suivants :

| Champ | Description |
|-------|-------------|
| `id` | Identifiant unique (UUID) |
| `source_pdf` | Nom du fichier PDF source |
| `periodical_title` | Titre du périodique |
| `year` | Année de publication |
| `issue_number` | Numéro du fascicule |
| `page_number` | Numéro de page |
| `bbox_x1/y1/x2/y2` | Coordonnées du bounding box (pixels) |
| `illust_width/height_px` | Dimensions de l'illustration (pixels) |
| `page_width/height_px` | Dimensions de la page (pixels) |
| `illust_*_ratio` | Coordonnées normalisées (0-1) |
| `illust_area_ratio` | Proportion de la page occupée |
| `detection_label` | Classe détectée (figure, figure_caption...) |
| `detection_score` | Score de confiance du modèle |
| `dpi` | Résolution de conversion |
| `output_image` | Nom du fichier image extrait |

## Pages debug

Les pages debug montrent TOUTES les détections du modèle, colorées par classe :
- **Vert vif** : `figure` (ce qu'on extrait)
- **Bleu clair** : `figure_caption`
- **Gris** : `plain text`
- **Orange** : `table`
- etc.

C'est très utile pour ajuster le `--score_threshold` et vérifier que le modèle distingue bien les illustrations du texte.

## Pour la suite

Les images extraites sont prêtes pour :
- **PixPlot** : visualisation par similarité (images JPEG dans `illustrations/`)
- **CLIP** : classification / recherche sémantique
- **Vectorisation graphique** : traitement avec potrace, vtracer, etc.
- **Base de données** : import du `metadata.json` dans SQLite, PostgreSQL, etc.

## Paramètres

| Argument | Défaut | Description |
|----------|--------|-------------|
| `--input_dir` | (requis) | Dossier des PDFs (recherche récursive) |
| `--output_dir` | (requis) | Dossier de sortie |
| `--model_dir` | `./model` | Dossier de stockage du modèle |
| `--dpi` | 300 | Résolution de conversion PDF→image |
| `--imgsz` | 1024 | Taille d'image pour l'inférence YOLO |
| `--score_threshold` | 0.2 | Seuil de confiance minimum |
| `--no_debug` | false | Désactiver les pages annotées |
| `--extract_classes` | figure | Classes à extraire |
