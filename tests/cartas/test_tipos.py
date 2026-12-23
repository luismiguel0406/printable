from datetime import date

import pytest

from cartas import tipos

HOY = date(2026, 12, 18)
RAFAEL = {"empresa": "G Soto Inventory", "ciudad": "Santo Domingo, República Dominicana", "fecha": "2026-12-18",
          "dirigida": "A quien pueda interesar", "genero": "M", "nombre": "rafael rey lantigua jorge",
          "cedula": "22300937400", "cargo": "Contador", "desde": "2022-01", "salario": "50,000",
          "firmante": "G. Soto", "cargo_firmante": "", "conducta": "on"}


def texto(bloques):
    return [b.plano for b in bloques]


def test_carta_de_trabajo_igual_a_la_de_luis():
    d = tipos.limpiar("trabajo", RAFAEL)
    t = texto(tipos.bloques("trabajo", d))
    assert t == [
        "G SOTO INVENTORY", "Santo Domingo, República Dominicana", "18 de diciembre de 2026", "CARTA DE TRABAJO",
        "A quien pueda interesar:",
        "Por medio de la presente hacemos constar que el señor Rafael Rey Lantigua Jorge, portador de la cédula de "
        "identidad y electoral No. 223-0093740-0, labora en nuestra empresa G Soto Inventory desde enero de 2022, "
        "desempeñando el cargo de Contador, con un salario mensual de RD$50,000.00 (cincuenta mil pesos dominicanos "
        "con 00/100).",
        "Durante el tiempo que ha laborado con nosotros, ha demostrado responsabilidad, honestidad y compromiso en el "
        "desempeño de sus funciones.",
        "La presente carta se expide a solicitud de la parte interesada, para los fines que estime convenientes, a los "
        "dieciocho (18) días del mes de diciembre del año dos mil veintiséis (2026).",
        "Atentamente,", "______________________________", "G. Soto", "G Soto Inventory",
    ]
    negritas = tipos.bloques("trabajo", d)[5].texto
    for dato in ("**Rafael Rey Lantigua Jorge**", "**223-0093740-0**", "**G Soto Inventory**", "**enero de 2022**",
                 "**Contador**", "**RD$50,000.00**"):
        assert dato in negritas


def test_trabajo_sin_salario_ni_cedula_y_en_femenino():
    d = tipos.limpiar("trabajo", {**RAFAEL, "genero": "F", "nombre": "Ana Pérez", "salario": "", "cedula": "",
                                  "conducta": ""})
    p = texto(tipos.bloques("trabajo", d))
    assert "que la señora Ana Pérez, labora en nuestra empresa G Soto Inventory desde enero de 2022, desempeñando el cargo de Contador." in p[5]
    assert not any("Durante el tiempo" in x for x in p)


def test_trabajo_con_cargo_del_firmante():
    d = tipos.limpiar("trabajo", {**RAFAEL, "cargo_firmante": "Gerente General"})
    assert texto(tipos.bloques("trabajo", d))[-3:] == ["G. Soto", "Gerente General", "G Soto Inventory"]


def test_trabajo_con_rnc_y_telefono_debajo_del_nombre():
    d = tipos.limpiar("trabajo", {**RAFAEL, "rnc": "131123456", "telefono_empresa": "(809) 555 1234"})
    b = tipos.bloques("trabajo", d)
    assert texto(b)[:3] == ["G SOTO INVENTORY", "RNC: 1-31-12345-6 · Tel.: 809-555-1234", "Santo Domingo, República Dominicana"]
    assert b[1].alinear == "centro" and b[0].despues < b[1].despues


@pytest.mark.parametrize("rnc,tel,linea", [("131-12345-6", "", "RNC: 1-31-12345-6"), ("", "8295550199", "Tel.: 829-555-0199"),
                                            ("22300937400", "", "RNC: 223-0093740-0"),               # persona física: su cédula
                                            ("", "1 809 555 1234", "Tel.: 809-555-1234"),
                                            ("en trámite", "809-555-1234 ext. 5", "RNC: en trámite · Tel.: 809-555-1234 ext. 5")])
def test_cada_uno_es_opcional_y_se_escribe_bien(rnc, tel, linea):
    d = tipos.limpiar("trabajo", {**RAFAEL, "rnc": rnc, "telefono_empresa": tel})
    assert texto(tipos.bloques("trabajo", d))[1] == linea


@pytest.mark.parametrize("posicion,orden", [("encima", ["logo", "G SOTO INVENTORY", "RNC: 1-31-12345-6"]),
                                             ("debajo", ["G SOTO INVENTORY", "RNC: 1-31-12345-6", "logo"])])
def test_rnc_con_logo(posicion, orden):
    d = tipos.limpiar("trabajo", {**RAFAEL, "rnc": "131123456", "logo_posicion": posicion})
    b = tipos.bloques("trabajo", d, logo="x.png")
    assert ["logo" if x.imagen else x.plano for x in b[:3]] == orden


def test_recomendacion_de_quien_ya_no_trabaja():
    d = tipos.limpiar("recomendacion", {**RAFAEL, "genero": "F", "nombre": "Ana Pérez", "hasta": "2025-06"})
    t = " ".join(texto(tipos.bloques("recomendacion", d)))
    assert "CARTA DE RECOMENDACIÓN" in t and "laboró en nuestra empresa" in t and "desde enero de 2022 hasta junio de 2025" in t
    assert "la recomendamos" in t and "portadora" in t


def test_no_objecion():
    d = tipos.limpiar("no_objecion", {**RAFAEL, "motivo": "viajar a los Estados Unidos del 5 al 20 de enero de 2027",
                                      "regreso": "2027-01-21"})
    t = " ".join(texto(tipos.bloques("no_objecion", d)))
    assert "CARTA DE NO OBJECIÓN" in t
    assert "no tiene objeción alguna en que el señor Rafael Rey Lantigua Jorge pueda viajar a los Estados Unidos" in t
    assert "21 de enero de 2027" in t


def test_renuncia_la_firma_el_empleado():
    d = tipos.limpiar("renuncia", {"ciudad": "Santo Domingo", "fecha": "2026-12-18", "empresa": "G Soto Inventory",
                                   "destinatario": "Gabriel Soto", "cargo_destinatario": "Gerente General",
                                   "genero": "M", "nombre": "Rafael Lantigua", "cedula": "22300937400",
                                   "cargo": "Contador", "ultimo_dia": "2027-01-15"})
    t = texto(tipos.bloques("renuncia", d))
    assert "CARTA DE RENUNCIA" in t
    assert any("renunciar de manera voluntaria al cargo de Contador" in x and "15 de enero de 2027" in x for x in t)
    assert t[-2:] == ["Rafael Lantigua", "Cédula No. 223-0093740-0"]
    assert "Distinguido señor:" in t
    d["genero_destinatario"] = "F"
    assert "Distinguida señora:" in texto(tipos.bloques("renuncia", d))


def test_vacaciones():
    d = tipos.limpiar("vacaciones", {"ciudad": "Santo Domingo", "fecha": "2026-12-18", "empresa": "G Soto Inventory",
                                     "destinatario": "", "genero": "F", "nombre": "Ana Pérez", "cedula": "",
                                     "cargo": "Cajera", "inicio": "2027-01-05", "fin": "2027-01-18", "dias": "10"})
    t = " ".join(texto(tipos.bloques("vacaciones", d)))
    assert "SOLICITUD DE VACACIONES" in t and "10 días laborables" in t
    assert "desde el 5 de enero de 2027 hasta el 18 de enero de 2027" in t


def test_poder():
    d = tipos.limpiar("poder", {"ciudad": "Santo Domingo", "fecha": "2026-12-18", "genero": "F", "nombre": "Ana Pérez",
                                "cedula": "00112345678", "domicilio": "Calle 5, Los Mina", "nacionalidad": "",
                                "genero_apoderado": "M", "apoderado": "José Gil", "cedula_apoderado": "40211111111",
                                "facultad": "retirar mi pasaporte en la Dirección General de Pasaportes"})
    t = " ".join(texto(tipos.bloques("poder", d)))
    assert "Yo, Ana Pérez, dominicana, mayor de edad, portadora de la cédula" in t
    assert "otorgo poder amplio y suficiente al señor José Gil, portador" in t
    assert "pueda retirar mi pasaporte" in t
    assert "Hecho y firmado en Santo Domingo, a los dieciocho (18) días" in t


@pytest.mark.parametrize("tipo", list(tipos.TIPOS))
def test_todos_los_tipos_funcionan_vacios(tipo):
    d = tipos.limpiar(tipo, {})
    assert tipos.bloques(tipo, d)
    assert tipos.faltan(tipo, d)  # sin datos no se puede imprimir


def test_faltan_nombra_los_campos():
    d = tipos.limpiar("trabajo", {**RAFAEL, "nombre": ""})
    assert tipos.faltan("trabajo", d) == ["Nombre completo"]


def test_contexto_para_plantillas_word():
    c = tipos.contexto("trabajo", tipos.limpiar("trabajo", RAFAEL))
    assert c["salario_letras"] == "cincuenta mil pesos dominicanos con 00/100"
    assert c["salario_cifras"] == "RD$50,000.00" and c["el_senor"] == "el señor" and c["portador"] == "portador"
    assert c["fecha_legal"].startswith("a los dieciocho") and c["desde_texto"] == "enero de 2022"
    assert c["parrafos"][0].startswith("Por medio de la presente")


def test_rnc_y_telefono_llegan_a_las_plantillas_word():
    d = tipos.limpiar("trabajo", {**RAFAEL, "rnc": "131123456", "telefono_empresa": "8095551234"})
    c = tipos.contexto("trabajo", d)
    assert (c["rnc"], c["telefono_empresa"]) == ("1-31-12345-6", "809-555-1234")
