"""
FR : Point d'entrée : lance le serveur web.   Usage :  python run.py
EN : Entry point: starts the web server.      Usage:  python run.py

Variables optionnelles / Optional variables (.env) :
    APP_HOST (défaut 127.0.0.1), PORT (défaut 5000), FLASK_DEBUG (1 = debug, jamais sur un serveur public)
(HOST est réservé à Weaviate / HOST is reserved for Weaviate.)
"""
import os

from app import app  # FR : l'import charge les modèles et l'index / EN: importing loads the models and the index


def main() -> None:
    """
    FR : Démarre le serveur de développement Flask. Le rechargement automatique est désactivé, sinon
         Flask relancerait le script et chargerait les modèles deux fois.
         En production, utilisez plutôt :  gunicorn -w 1 --threads 4 app:app
    EN : Starts the Flask development server. The auto-reloader is disabled, otherwise Flask would
         restart the script and load the models twice.
         In production, use instead:  gunicorn -w 1 --threads 4 app:app
    """
    app.run(
        host=os.environ.get("APP_HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "5000")),
        debug=os.environ.get("FLASK_DEBUG") == "1",
        use_reloader=False,
    )


if __name__ == "__main__":
    main()
