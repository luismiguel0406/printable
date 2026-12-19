"""Ayudas de las pruebas para los documentos que viven en la carpeta (no en la base de datos)."""

from cartas import almacen as almacen_cartas
from curriculos import almacen as almacen_cv


def unico_cv():
    cvs = almacen_cv.todos()
    assert len(cvs) == 1, f"se esperaba 1 currículum y hay {len(cvs)}"
    return cvs[0]


def ultima_carta():
    return almacen_cartas.todas()[0] if almacen_cartas.todas() else None


def unica_carta():
    cartas = almacen_cartas.todas()
    assert len(cartas) == 1, f"se esperaba 1 carta y hay {len(cartas)}"
    return cartas[0]


def transcripciones(cv=None):
    return almacen_cv.transcripciones((cv or unico_cv()).pk)
