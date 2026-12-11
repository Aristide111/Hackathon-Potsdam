# EXPLORE: Flask Application

A Flask application for exploring environmental periodicals (1960–2000) **through both text and images**, using a vector database.

---

This application is one of the outcomes of the *Environments in and as Networks: A Digital Humanities Hackathon*, organized by the University of Potsdam.

It was developed on the occasion of the *EcoMedia Workshop on Historical Ecological Periodicals*, organized by the Huma-Num PictorIA consortium at the DataLab of the National Library of France (BnF).

**Team:** Silvan Auf der Maur, Aristide Curtelin, Sybille Neumeyer, Birgit Schneider and Julien Schuh.

## 1. Installation

**Requirements:** Python 3.12, approximately 6 GB of disk space for the models and, ideally, a GPU (CPU execution is also supported, but will be slower).

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # Then configure the variables (see § 2)
```

On first launch, the **BGE-M3** and **SigLIP 2** models, along with the EcoMedia vectors (`.cache/ecomedia/`), are automatically downloaded. This may take a few minutes.

## 2. Configuration (`.env`)

| Variable | Description | Required |
|---|---|---|
| `HOST`, `GRPC_HOST` | HTTP and gRPC addresses of the Weaviate Cloud cluster | Yes |
| `WEAVIATE_API_KEY` | Weaviate API key (use a **read-only key**) | Yes |
| `ROOT_URL` | URL of the cloud storage hosting images and PDFs (Weaviate paths are appended to this URL) | Yes, to display images and PDFs |
| `SECRET_KEY` | Key used to sign sessions and CSRF tokens | Yes, but automatically generated if missing |
| `COOKIE_SECURE` | Set to `1` if the application is served over HTTPS | Recommended |
| `APP_HOST`, `PORT` | Server listening address (`127.0.0.1` by default) and port (`5000` by default). Note that `HOST` is reserved for Weaviate. | No |
| `LOG_LEVEL`, `FLASK_DEBUG` | Logging level and debug mode configuration | No |

## 3. Running the application

Before starting the application, make sure to start the virtual machine hosting the vector database.

```bash
python run.py
```

The application is then available at:

`http://127.0.0.1:5000`

## 4. Architecture

```text
run.py               Application entry point
app.py               Flask routes
connect_2_db.py      Connection to Weaviate Cloud
embed_text.py        Models: BGE-M3 (text) and SigLIP 2 (image/text)
rest_api.py          Search across Weaviate text collections
siglip_index.py      Image metadata retrieval from Weaviate and BM25 keyword search
ecomedia_vectors.py  EcoMedia vector index (768 dimensions) loaded into memory, using cosine similarity
templates/           HTML templates: base.html, index.html, query.html
static/              CSS, JavaScript, fonts (Windsor-Hand.otf) and images
.cache/ecomedia/     Downloaded vector cache (regenerable; do not commit to version control)
```

### Image search workflow

1. The user submits a search query.
2. The query is converted into a vector using **SigLIP 2** (768 dimensions).
3. This vector is compared against the EcoMedia vectors using cosine similarity.
4. The top N most relevant results are selected.
5. Their metadata (captions, tags and topics) is retrieved through **a single Weaviate query**.
6. Results are displayed using their cloud storage URLs.

### Resource distribution

**Locally hosted resources:**
- Application source code.
- Interface logos and graphical assets.
- EcoMedia vector cache.
- Models downloaded from Hugging Face.

**Cloud-hosted resources:**
- Images.
- PDF files.
- Thumbnails.
- Metadata stored in Weaviate.

---

# EXPLORE : application Flask

Application Flask permettant d'explorer la presse écologiste (1960–2000) **à travers le texte et l'image**, grâce à une base de données vectorielle.

---

Cette application est l'un des résultats du hackathon *Environments in and as Networks: A Digital Humanities Hackathon*, organisé par l'Université de Potsdam.

Elle a été développée à l'occasion de l'atelier *EcoMedia Workshop on Historical Ecological Periodicals*, organisé par le consortium Huma-Num PictorIA au sein du DataLab de la Bibliothèque nationale de France (BnF).

**Équipe :** Silvan Auf der Maur, Aristide Curtelin, Sybille Neumeyer, Birgit Schneider et Julien Schuh.

## 1. Installation

**Prérequis :** Python 3.12, environ 6 Go d'espace disque pour les modèles et, idéalement, un GPU (l'exécution sur CPU reste possible, mais sera plus lente).

```bash
python -m venv .venv
source .venv/bin/activate          # Windows : .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # Puis renseigner les variables (voir § 2)
```

Au premier lancement, les modèles **BGE-M3** et **SigLIP 2**, ainsi que les vecteurs EcoMedia (`.cache/ecomedia/`), sont téléchargés automatiquement. Cette opération peut prendre quelques minutes.

## 2. Configuration (`.env`)

| Variable | Rôle | Obligatoire |
|---|---|---|
| `HOST`, `GRPC_HOST` | Adresses HTTP et gRPC du cluster Weaviate Cloud | Oui |
| `WEAVIATE_API_KEY` | Clé API Weaviate (utiliser une clé **en lecture seule**) | Oui |
| `ROOT_URL` | URL du stockage cloud des images et des PDF (les chemins fournis par Weaviate y sont ajoutés) | Oui, pour afficher les images et les PDF |
| `SECRET_KEY` | Clé utilisée pour signer les sessions et les jetons anti-CSRF | Oui, mais générée automatiquement si elle est absente |
| `COOKIE_SECURE` | Définir à `1` si l'application est accessible en HTTPS | Recommandé |
| `APP_HOST`, `PORT` | Adresse d'écoute (`127.0.0.1` par défaut) et port du serveur (`5000` par défaut). À distinguer de `HOST`, réservé à Weaviate. | Non |
| `LOG_LEVEL`, `FLASK_DEBUG` | Niveau de journalisation et activation du mode débogage | Non |

## 3. Lancement

Avant de démarrer l'application, penser à démarrer la machine virtuelle hébergeant la base de données vectorielle.

```bash
python run.py
```

L'application est ensuite accessible à l'adresse :

`http://127.0.0.1:5000`

## 4. Architecture

```text
run.py               Lancement de l'application
app.py               Routes Flask
connect_2_db.py      Connexion à Weaviate Cloud
embed_text.py        Modèles : BGE-M3 (texte) et SigLIP 2 (image/texte)
rest_api.py          Recherche dans les collections textuelles Weaviate
siglip_index.py      Métadonnées des images dans Weaviate et recherche BM25 (mots-clés)
ecomedia_vectors.py  Index vectoriel EcoMedia (768 dimensions) en mémoire, avec similarité cosinus
templates/           Templates HTML : base.html, index.html, query.html
static/              CSS, JavaScript, polices (Windsor-Hand.otf) et images
.cache/ecomedia/     Cache des vecteurs téléchargés (régénérable, à ne pas versionner)
```

### Flux d'une recherche d'images

1. L'utilisateur saisit une requête.
2. La requête est transformée en vecteur par **SigLIP 2** (768 dimensions).
3. Ce vecteur est comparé aux vecteurs EcoMedia à l'aide d'une mesure de similarité cosinus.
4. Les N résultats les plus pertinents sont sélectionnés.
5. Leurs métadonnées (légendes, tags et thématiques) sont récupérées au moyen d'**une seule requête Weaviate**.
6. Les résultats sont affichés à partir de leurs URL de stockage dans le cloud.

### Répartition des ressources

**Ressources locales :**
- Le code source de l'application.
- Les logos et éléments graphiques de l'interface.
- Le cache des vecteurs EcoMedia.
- Les modèles téléchargés depuis Hugging Face.

**Ressources hébergées dans le cloud :**
- Les images.
- Les fichiers PDF.
- Les miniatures.
- Les métadonnées stockées dans Weaviate.


# EXPLORE: Flask-Anwendung

Eine Flask-Anwendung zur Erkundung ökologischer Zeitschriften und Periodika (1960–2000) **anhand von Texten und Bildern** mithilfe einer Vektordatenbank.

---

Diese Anwendung ist eines der Ergebnisse des Hackathons *Environments in and as Networks: A Digital Humanities Hackathon*, der von der Universität Potsdam organisiert wurde.

Sie wurde im Rahmen des Workshops *EcoMedia Workshop on Historical Ecological Periodicals* entwickelt, der vom Huma-Num-Konsortium PictorIA im DataLab der Französischen Nationalbibliothek (Bibliothèque nationale de France, BnF) organisiert wurde.

**Team:** Silvan Auf der Maur, Aristide Curtelin, Sybille Neumeyer, Birgit Schneider und Julien Schuh.

## 1. Installation

**Voraussetzungen:** Python 3.12, etwa 6 GB freier Festplattenspeicher für die Modelle und idealerweise eine GPU (die Ausführung auf der CPU ist ebenfalls möglich, jedoch langsamer).

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # Anschließend die Variablen konfigurieren (siehe § 2)
```

Beim ersten Start werden die Modelle **BGE-M3** und **SigLIP 2** sowie die EcoMedia-Vektoren (`.cache/ecomedia/`) automatisch heruntergeladen. Dieser Vorgang kann einige Minuten dauern.

## 2. Konfiguration (`.env`)

| Variable | Beschreibung | Erforderlich |
|---|---|---|
| `HOST`, `GRPC_HOST` | HTTP- und gRPC-Adressen des Weaviate-Cloud-Clusters | Ja |
| `WEAVIATE_API_KEY` | Weaviate-API-Schlüssel (einen **Schlüssel mit Leseberechtigung** verwenden) | Ja |
| `ROOT_URL` | URL des Cloud-Speichers für Bilder und PDF-Dateien (die von Weaviate gelieferten Pfade werden an diese URL angehängt) | Ja, für die Anzeige von Bildern und PDFs |
| `SECRET_KEY` | Schlüssel zum Signieren von Sitzungen und CSRF-Tokens | Ja, wird jedoch automatisch generiert, wenn er nicht angegeben ist |
| `COOKIE_SECURE` | Auf `1` setzen, wenn die Anwendung über HTTPS bereitgestellt wird | Empfohlen |
| `APP_HOST`, `PORT` | Adresse, an der der Server erreichbar ist (`127.0.0.1` als Standardwert), und Server-Port (`5000` als Standardwert). Nicht mit `HOST` verwechseln, das ausschließlich für Weaviate verwendet wird. | Nein |
| `LOG_LEVEL`, `FLASK_DEBUG` | Protokollierungsstufe und Aktivierung des Debug-Modus | Nein |

## 3. Anwendung starten

Vor dem Start der Anwendung muss die virtuelle Maschine gestartet werden, auf der die Vektordatenbank gehostet wird.

```bash
python run.py
```

Die Anwendung ist anschließend unter folgender Adresse erreichbar:

`http://127.0.0.1:5000`

## 4. Architektur

```text
run.py               Start der Anwendung
app.py               Flask-Routen
connect_2_db.py      Verbindung zu Weaviate Cloud
embed_text.py        Modelle: BGE-M3 (Text) und SigLIP 2 (Bild/Text)
rest_api.py          Suche in den Textsammlungen von Weaviate
siglip_index.py      Bildmetadaten aus Weaviate und BM25-Schlüsselwortsuche
ecomedia_vectors.py  EcoMedia-Vektorindex (768 Dimensionen) im Arbeitsspeicher, mit Kosinusähnlichkeit
templates/           HTML-Templates: base.html, index.html, query.html
static/              CSS, JavaScript, Schriftarten (Windsor-Hand.otf) und Bilder
.cache/ecomedia/     Cache der heruntergeladenen Vektoren (regenerierbar; nicht versionieren)
```

### Ablauf einer Bildsuche

1. Der Benutzer gibt eine Suchanfrage ein.
2. Die Anfrage wird mithilfe von **SigLIP 2** in einen Vektor umgewandelt (768 Dimensionen).
3. Dieser Vektor wird anhand der Kosinusähnlichkeit mit den EcoMedia-Vektoren verglichen.
4. Die N relevantesten Ergebnisse werden ausgewählt.
5. Die zugehörigen Metadaten (Bildunterschriften, Tags und Themen) werden mit **einer einzigen Weaviate-Abfrage** abgerufen.
6. Die Ergebnisse werden mithilfe ihrer Cloud-Speicher-URLs angezeigt.

### Verteilung der Ressourcen

**Lokal gespeicherte Ressourcen:**
- Der Quellcode der Anwendung.
- Logos und grafische Elemente der Benutzeroberfläche.
- Der EcoMedia-Vektorcache.
- Die von Hugging Face heruntergeladenen Modelle.

**In der Cloud gehostete Ressourcen:**
- Bilder.
- PDF-Dateien.
- Vorschaubilder (Thumbnails).
- In Weaviate gespeicherte Metadaten.