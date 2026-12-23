"""Números, montos y fechas en letras, como se escriben en las cartas dominicanas."""

import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

UNIDADES = ["cero", "uno", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve", "diez", "once", "doce",
            "trece", "catorce", "quince", "dieciséis", "diecisiete", "dieciocho", "diecinueve", "veinte", "veintiuno",
            "veintidós", "veintitrés", "veinticuatro", "veinticinco", "veintiséis", "veintisiete", "veintiocho",
            "veintinueve"]
DECENAS = {30: "treinta", 40: "cuarenta", 50: "cincuenta", 60: "sesenta", 70: "setenta", 80: "ochenta", 90: "noventa"}
CENTENAS = {1: "ciento", 2: "doscientos", 3: "trescientos", 4: "cuatrocientos", 5: "quinientos", 6: "seiscientos",
            7: "setecientos", 8: "ochocientos", 9: "novecientos"}
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]


def _menor_de_mil(n: int) -> str:
    if n < 30:
        return UNIDADES[n]
    if n < 100:
        d, u = divmod(n, 10)
        return DECENAS[d * 10] + (f" y {UNIDADES[u]}" if u else "")
    if n == 100:
        return "cien"
    c, resto = divmod(n, 100)
    return CENTENAS[c] + (f" {_menor_de_mil(resto)}" if resto else "")


def _apocope(texto: str) -> str:
    """«uno» delante de mil/millones/pesos pasa a «un»; «veintiuno» a «veintiún»."""
    if texto.endswith("veintiuno"):
        return texto[:-len("veintiuno")] + "veintiún"
    if texto == "uno" or texto.endswith(" uno"):
        return texto[:-3] + "un"
    return texto


def numero(n: int) -> str:
    n = int(n)
    if n < 1000:
        return _menor_de_mil(n)
    if n < 1_000_000:
        miles, resto = divmod(n, 1000)
        cabeza = "mil" if miles == 1 else f"{_apocope(_menor_de_mil(miles))} mil"
        return cabeza + (f" {_menor_de_mil(resto)}" if resto else "")
    millones, resto = divmod(n, 1_000_000)
    cabeza = "un millón" if millones == 1 else f"{_apocope(numero(millones))} millones"
    return cabeza + (f" {numero(resto)}" if resto else "")


def monto(valor: Decimal) -> str:
    valor = Decimal(valor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    enteros = int(valor)
    centavos = int((valor - enteros) * 100)
    palabras = _apocope(numero(enteros))
    if enteros == 1:
        moneda = "peso dominicano"
    elif enteros % 1_000_000 == 0:
        moneda = "de pesos dominicanos"
    else:
        moneda = "pesos dominicanos"
    return f"{palabras} {moneda} con {centavos:02d}/100"


def monto_cifras(valor: Decimal) -> str:
    return f"RD${Decimal(valor):,.2f}"


def fecha_larga(d: date) -> str:
    return f"{d.day} de {MESES[d.month - 1]} de {d.year}"


def fecha_legal(d: date) -> str:
    resto = f"del mes de {MESES[d.month - 1]} del año {numero(d.year)} ({d.year})"
    if d.day == 1:
        return f"al primer (1er) día {resto}"
    return f"a los {numero(d.day)} ({d.day}) días {resto}"


def mes_anio(valor: str) -> str:
    m = re.fullmatch(r"(\d{4})-(\d{2})", (valor or "").strip())
    if not m or not 1 <= int(m.group(2)) <= 12:
        return ""
    return f"{MESES[int(m.group(2)) - 1]} de {m.group(1)}"


def cedula(texto: str) -> str:
    limpio = (texto or "").strip()
    digitos = re.sub(r"[\s-]", "", limpio)
    if re.fullmatch(r"\d{11}", digitos):
        return f"{digitos[:3]}-{digitos[3:10]}-{digitos[10]}"
    return limpio


def rnc(texto: str) -> str:
    """9 dígitos → 1-31-12345-6. Una persona física usa su cédula como RNC."""
    limpio = (texto or "").strip()
    digitos = re.sub(r"[\s-]", "", limpio)
    if re.fullmatch(r"\d{9}", digitos):
        return f"{digitos[0]}-{digitos[1:3]}-{digitos[3:8]}-{digitos[8]}"
    return cedula(limpio)


def telefono(texto: str) -> str:
    limpio = (texto or "").strip()
    digitos = re.sub(r"[\s().+-]", "", limpio)
    if m := re.fullmatch(r"1?(\d{3})(\d{3})(\d{4})", digitos):
        return "-".join(m.groups())
    return limpio
