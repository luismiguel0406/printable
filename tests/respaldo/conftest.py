import sqlite3
from contextlib import closing

import pytest


@pytest.fixture(autouse=True)
def base_copiable(monkeypatch, request):
    """Las pruebas corren dentro de una transacción y ahí SQLite no deja usar su copia en línea: se vuelca el contenido.
    La copia de verdad se prueba en test_restaurar.py, con procesos aparte."""
    if "restaurar" in request.module.__name__:
        return
    from django.db import connection

    from respaldo import copiar

    def volcar(destino):
        with closing(sqlite3.connect(destino)) as c:
            c.executescript("PRAGMA foreign_keys=OFF;" + "\n".join(connection.connection.iterdump()))
    monkeypatch.setattr(copiar, "copiar_base", volcar)
