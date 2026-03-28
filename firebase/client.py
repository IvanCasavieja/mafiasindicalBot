from __future__ import annotations

from pathlib import Path

import firebase_admin
from firebase_admin import credentials, firestore

from config.settings import Settings

_firestore_client: firestore.Client | None = None


def get_firestore_client(settings: Settings) -> firestore.Client:
    global _firestore_client

    if _firestore_client is not None:
        return _firestore_client

    credentials_path = Path(settings.firebase_credentials_path).expanduser().resolve()
    if not credentials_path.is_file():
        raise FileNotFoundError(
            f"No se encontro el archivo de credenciales en: {credentials_path}"
        )

    cred = credentials.Certificate(str(credentials_path))

    try:
        app = firebase_admin.get_app()
    except ValueError:
        app = firebase_admin.initialize_app(
            cred,
            options={"projectId": settings.firebase_project_id},
        )

    _firestore_client = firestore.client(app=app)
    return _firestore_client
