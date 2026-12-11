"""
FR : Connexion au cluster Weaviate Cloud (lecture seule côté application).
EN : Connection to the Weaviate Cloud cluster (the application only reads).

Variables d'environnement requises / Required environment variables :
    HOST, GRPC_HOST, WEAVIATE_API_KEY
"""
import os

import weaviate
from dotenv import load_dotenv
from weaviate.classes.init import AdditionalConfig, Auth, Timeout

load_dotenv()

REQUIRED_VARS = ("HOST", "GRPC_HOST", "WEAVIATE_API_KEY")
UNAVAILABLE_MESSAGE = "Merci de lancer l'instance Weaviate."

_UNAVAILABLE_CLASSES = {
    "WeaviateConnectionError", "WeaviateStartUpError", "WeaviateTimeoutError",
    "ConnectError", "ConnectTimeout", "ReadTimeout", "TimeoutException", "AioRpcError",
}
_UNAVAILABLE_WORDS = (
    "timed out", "timeout", "deadline exceeded", "unavailable", "connection refused",
    "connect error", "all connection attempts failed", "name or service not known",
)


class WeaviateUnavailable(RuntimeError):
    """
    FR : Levée quand l'instance Weaviate ne répond pas (arrêtée, en veille, timeout).
    EN : Raised when the Weaviate instance does not answer (stopped, sleeping, timeout).
    """


def is_unavailable(exc: BaseException) -> bool:
    """
    FR : Dit si une exception (ou l'une de ses causes) signifie « Weaviate injoignable » : timeout,
         connexion refusée, service indisponible. Sert à afficher un message simple et actionnable.
    EN : Tells whether an exception (or one of its causes) means "Weaviate unreachable": timeout,
         connection refused, service unavailable. Used to show a simple, actionable message.
    """
    seen = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        if type(exc).__name__ in _UNAVAILABLE_CLASSES or isinstance(exc, (TimeoutError, ConnectionError)):
            return True
        if any(word in str(exc).lower() for word in _UNAVAILABLE_WORDS):
            return True
        exc = exc.__cause__ or exc.__context__
    return False


def connect_to_weaviate() -> weaviate.WeaviateClient:
    """
    FR : Ouvre et retourne un client Weaviate connecté en HTTPS/gRPC (port 443) avec une clé API.
         Vérifie d'abord les variables d'environnement. Si l'instance ne répond pas (timeout,
         connexion refusée), lève WeaviateUnavailable (« Merci de lancer l'instance Weaviate. »).
         Les autres erreurs (ex. clé API refusée) sont relancées telles quelles.
         Le client doit être fermé par l'appelant (client.close()).
    EN : Opens and returns a Weaviate client connected over HTTPS/gRPC (port 443) with an API key.
         First checks the environment variables. If the instance does not answer (timeout,
         connection refused), raises WeaviateUnavailable ("Please start the Weaviate instance").
         Other errors (e.g. rejected API key) are re-raised unchanged.
         The caller must close the client (client.close()).
    """
    missing = [name for name in REQUIRED_VARS if not os.environ.get(name)]
    if missing:
        raise RuntimeError(f"Variables d'environnement manquantes / missing: {', '.join(missing)}")

    try:
        return weaviate.connect_to_custom(
            http_host=os.environ["HOST"],
            http_port=443,
            http_secure=True,
            grpc_host=os.environ["GRPC_HOST"],
            grpc_port=443,
            grpc_secure=True,
            auth_credentials=Auth.api_key(os.environ["WEAVIATE_API_KEY"]),
            additional_config=AdditionalConfig(timeout=Timeout(init=15, query=60, insert=120)),
        )
    except Exception as exc:
        if is_unavailable(exc):
            raise WeaviateUnavailable(UNAVAILABLE_MESSAGE) from exc
        raise
