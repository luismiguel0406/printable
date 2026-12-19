from datetime import date
from decimal import Decimal

import pytest

from cartas import letras


@pytest.mark.parametrize("n,texto", [
    (0, "cero"), (1, "uno"), (15, "quince"), (16, "dieciséis"), (21, "veintiuno"), (22, "veintidós"),
    (30, "treinta"), (31, "treinta y uno"), (100, "cien"), (101, "ciento uno"), (500, "quinientos"),
    (999, "novecientos noventa y nueve"), (1000, "mil"), (1001, "mil uno"), (2026, "dos mil veintiséis"),
    (21000, "veintiún mil"), (50000, "cincuenta mil"), (100000, "cien mil"), (101000, "ciento un mil"),
    (1_000_000, "un millón"), (2_500_350, "dos millones quinientos mil trescientos cincuenta"),
])
def test_numero(n, texto):
    assert letras.numero(n) == texto


@pytest.mark.parametrize("valor,texto", [
    ("50000", "cincuenta mil pesos dominicanos con 00/100"),
    ("1", "un peso dominicano con 00/100"),
    ("21000.5", "veintiún mil pesos dominicanos con 50/100"),
    ("1000000", "un millón de pesos dominicanos con 00/100"),
    ("35250.75", "treinta y cinco mil doscientos cincuenta pesos dominicanos con 75/100"),
])
def test_monto(valor, texto):
    assert letras.monto(Decimal(valor)) == texto


def test_monto_con_numero():
    assert letras.monto_cifras(Decimal("50000")) == "RD$50,000.00"


def test_fechas():
    d = date(2026, 12, 18)
    assert letras.fecha_larga(d) == "18 de diciembre de 2026"
    assert letras.fecha_legal(d) == "a los dieciocho (18) días del mes de diciembre del año dos mil veintiséis (2026)"
    assert letras.fecha_legal(date(2027, 3, 1)) == "al primer (1er) día del mes de marzo del año dos mil veintisiete (2027)"


def test_mes_anio():
    assert letras.mes_anio("2022-01") == "enero de 2022"
    assert letras.mes_anio("") == ""
    assert letras.mes_anio("basura") == ""


@pytest.mark.parametrize("entrada,salida", [
    ("22300937400", "223-0093740-0"), ("223-0093740-0", "223-0093740-0"), (" 223 0093740 0 ", "223-0093740-0"),
    ("AB123", "AB123"), ("", ""),
])
def test_cedula(entrada, salida):
    assert letras.cedula(entrada) == salida
