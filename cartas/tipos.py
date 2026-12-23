"""Los tipos de carta: sus campos y su texto. El texto sale como bloques (párrafos con **negritas**)."""

import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation

from django.utils import timezone

from curriculos.datos import nombre_propio, primera_mayuscula

from . import letras

CIUDAD = "Santo Domingo, República Dominicana"
LINEA_FIRMA = "______________________________"


@dataclass
class Campo:
    nombre: str
    etiqueta: str
    tipo: str = "texto"        # texto | largo | genero | mes | fecha | monto | numero | casilla
    requerido: bool = False
    largo: int = 120
    ayuda: str = ""
    defecto: str = ""
    grupo: str = ""


@dataclass
class Bloque:
    texto: str                  # con **negritas**
    alinear: str = "just"       # izq | centro | der | just
    negrita: bool = False
    tam: int = 12
    despues: int = 12           # puntos de espacio después
    imagen: str = ""            # logo: ruta del archivo (PDF y Word) o dirección (vista previa)

    @property
    def plano(self) -> str:
        return self.texto.replace("**", "")


@dataclass
class Tipo:
    nombre: str
    titulo: str
    campos: list[Campo] = field(default_factory=list)
    descripcion: str = ""


# --- campos reutilizados -------------------------------------------------------------------------------------------
def _carta(): return [Campo("ciudad", "Ciudad", defecto=CIUDAD, grupo="Carta"),
                      Campo("fecha", "Fecha de la carta", "fecha", ayuda="Vacía = hoy", grupo="Carta")]


def _empresa(): return [Campo("empresa", "Empresa", requerido=True, grupo="Empresa"),
                        Campo("firmante", "Quién firma", requerido=True, ayuda="Ej.: Lic. Gabriel Soto", grupo="Empresa"),
                        Campo("cargo_firmante", "Cargo de quien firma", ayuda="Opcional. Ej.: Gerente General", grupo="Empresa"),
                        Campo("dirigida", "Dirigida a", defecto="A quien pueda interesar", grupo="Empresa"),
                        Campo("logo_posicion", "Logo de la empresa", "logo", defecto="encima", grupo="Empresa")]


def _empresa_con_datos():
    """La de la carta de trabajo: además, RNC y teléfono debajo del nombre."""
    campos = _empresa()
    campos[1:1] = [Campo("rnc", "RNC", largo=20, ayuda="Opcional", grupo="Empresa"),
                   Campo("telefono_empresa", "Teléfono de la empresa", largo=40, ayuda="Opcional", grupo="Empresa")]
    return campos


def _persona(): return [Campo("genero", "Es", "genero", defecto="M", grupo="Empleado"),
                        Campo("nombre", "Nombre completo", requerido=True, largo=80, grupo="Empleado"),
                        Campo("cedula", "Cédula", largo=20, ayuda="Opcional", grupo="Empleado")]


def _jefe(): return [Campo("empresa", "Empresa", requerido=True, grupo="Para"),
                     Campo("destinatario", "Para (nombre del jefe o encargado)", ayuda="Opcional", grupo="Para"),
                     Campo("genero_destinatario", "Esa persona es", "genero", defecto="M", grupo="Para"),
                     Campo("cargo_destinatario", "Su cargo", ayuda="Opcional", grupo="Para")]


TIPOS: dict[str, Tipo] = {
    "trabajo": Tipo("Carta de trabajo", "CARTA DE TRABAJO", _carta() + _empresa_con_datos() + _persona() + [
        Campo("cargo", "Cargo", requerido=True, grupo="Empleado"),
        Campo("desde", "Trabaja desde", "mes", requerido=True, grupo="Empleado"),
        Campo("salario", "Salario mensual (RD$)", "monto", ayuda="Opcional", grupo="Empleado"),
        Campo("conducta", "Incluir «ha demostrado responsabilidad, honestidad…»", "casilla", defecto="on", grupo="Empleado"),
    ]),
    "recomendacion": Tipo("Carta de recomendación", "CARTA DE RECOMENDACIÓN", _carta() + _empresa() + _persona() + [
        Campo("cargo", "Cargo", requerido=True, grupo="Empleado"),
        Campo("desde", "Trabajó desde", "mes", requerido=True, grupo="Empleado"),
        Campo("hasta", "Hasta", "mes", ayuda="Vacío = todavía trabaja ahí", grupo="Empleado"),
    ]),
    "no_objecion": Tipo("Carta de no objeción", "CARTA DE NO OBJECIÓN", _carta() + _empresa() + _persona() + [
        Campo("cargo", "Cargo", requerido=True, grupo="Empleado"),
        Campo("desde", "Trabaja desde", "mes", requerido=True, grupo="Empleado"),
        Campo("motivo", "No hay objeción en que pueda…", "largo", requerido=True, largo=400,
              ayuda="Empieza con el verbo. Ej.: viajar a los Estados Unidos del 5 al 20 de enero", grupo="Permiso"),
        Campo("regreso", "Vuelve a trabajar el", "fecha", ayuda="Opcional", grupo="Permiso"),
    ]),
    "renuncia": Tipo("Carta de renuncia", "CARTA DE RENUNCIA", _carta() + _jefe() + _persona() + [
        Campo("cargo", "Su cargo", requerido=True, grupo="Empleado"),
        Campo("ultimo_dia", "Último día de trabajo", "fecha", requerido=True, grupo="Empleado"),
        Campo("motivo", "Motivo", "largo", largo=600, ayuda="Opcional. Un párrafo propio.", grupo="Empleado"),
    ]),
    "vacaciones": Tipo("Solicitud de vacaciones", "SOLICITUD DE VACACIONES", _carta() + _jefe() + _persona() + [
        Campo("cargo", "Su cargo", requerido=True, grupo="Empleado"),
        Campo("inicio", "Desde", "fecha", requerido=True, grupo="Vacaciones"),
        Campo("fin", "Hasta", "fecha", requerido=True, grupo="Vacaciones"),
        Campo("dias", "Días laborables", "numero", ayuda="Opcional", grupo="Vacaciones"),
    ]),
    "poder": Tipo("Poder simple", "PODER", _carta() + [
        Campo("genero", "Quien da el poder es", "genero", defecto="M", grupo="Quien da el poder"),
        Campo("nombre", "Nombre completo", requerido=True, largo=80, grupo="Quien da el poder"),
        Campo("cedula", "Cédula", requerido=True, largo=20, grupo="Quien da el poder"),
        Campo("nacionalidad", "Nacionalidad", ayuda="Vacía = dominicano/a", grupo="Quien da el poder"),
        Campo("domicilio", "Dirección", requerido=True, grupo="Quien da el poder"),
        Campo("genero_apoderado", "Quien recibe el poder es", "genero", defecto="M", grupo="Quien recibe el poder"),
        Campo("apoderado", "Nombre completo", requerido=True, largo=80, grupo="Quien recibe el poder"),
        Campo("cedula_apoderado", "Cédula", requerido=True, largo=20, grupo="Quien recibe el poder"),
        Campo("facultad", "Para que pueda…", "largo", requerido=True, largo=600,
              ayuda="Empieza con el verbo. Ej.: retirar mi pasaporte en la Dirección General de Pasaportes",
              grupo="Quien recibe el poder"),
    ]),
}

for _clave, _texto in {"trabajo": "La empresa hace constar que la persona trabaja ahí.",
                       "recomendacion": "La empresa recomienda a alguien que trabaja o trabajó ahí.",
                       "no_objecion": "La empresa no se opone a un viaje, estudio u otro permiso.",
                       "renuncia": "El empleado le avisa a la empresa que se va.",
                       "vacaciones": "El empleado pide sus días de vacaciones.",
                       "poder": "Una persona autoriza a otra a hacer una diligencia por ella."}.items():
    TIPOS[_clave].descripcion = _texto


# --- limpiar --------------------------------------------------------------------------------------------------------
def _fecha(valor: str) -> str:
    try:
        return date.fromisoformat((valor or "").strip()).isoformat()
    except ValueError:
        return ""


def _monto(valor: str) -> str:
    texto = re.sub(r"[^\d.]", "", (valor or "").replace("RD$", ""))
    try:
        n = Decimal(texto)
    except InvalidOperation:
        return ""
    return f"{n:.2f}" if n > 0 else ""


def limpiar(tipo: str, post) -> dict:
    t = TIPOS[tipo]
    d = {}
    for c in t.campos:
        bruto = post.get(c.nombre)
        if c.tipo == "casilla":
            d[c.nombre] = "on" if (bruto if bruto is not None else (c.defecto if not post else "")) else ""
            continue
        valor = " ".join(str(bruto if bruto is not None else "").split())[:c.largo] if c.tipo != "largo" \
            else str(bruto or "").strip()[:c.largo]
        if c.tipo == "genero":
            valor = valor if valor in ("M", "F") else c.defecto
        elif c.tipo == "logo":
            valor = valor if valor in ("encima", "debajo") else c.defecto
        elif c.tipo == "fecha":
            valor = _fecha(valor)
        elif c.tipo == "mes":
            valor = valor if letras.mes_anio(valor) else ""
        elif c.tipo == "monto":
            valor = _monto(valor)
        elif c.tipo == "numero":
            valor = valor if valor.isdigit() else ""
        elif c.nombre in ("nombre", "apoderado", "destinatario", "firmante"):
            valor = nombre_propio(valor)
        elif c.nombre.startswith("cedula"):
            valor = letras.cedula(valor)
        elif c.nombre == "rnc":
            valor = letras.rnc(valor)
        elif c.nombre == "telefono_empresa":
            valor = letras.telefono(valor)
        elif c.nombre in ("cargo", "cargo_firmante", "cargo_destinatario"):
            valor = primera_mayuscula(valor)
        if not valor and c.defecto and c.tipo not in ("genero",):
            valor = c.defecto
        d[c.nombre] = valor
    return d


def faltan(tipo: str, d: dict) -> list[str]:
    return [c.etiqueta for c in TIPOS[tipo].campos if c.requerido and not d.get(c.nombre)]


# --- texto ----------------------------------------------------------------------------------------------------------
def _g(genero: str, m: str, f: str) -> str:
    return f if genero == "F" else m


def _hoy(d: dict) -> date:
    return date.fromisoformat(d["fecha"]) if d.get("fecha") else timezone.localdate()


def _b(texto: str) -> str:
    return f"**{texto}**" if texto else "…"


def _encabezado(tipo: str, d: dict, membrete: bool, logo=None) -> list[Bloque]:
    hoy = _hoy(d)
    bloques = [Bloque(_b(d.get("empresa", "").upper()) if d.get("empresa") else "", "centro", True, 14, 30)] if membrete else []
    contacto = " · ".join(f"{t} {d[k]}" for t, k in (("RNC:", "rnc"), ("Tel.:", "telefono_empresa")) if d.get(k))
    if membrete and contacto:
        bloques[0].despues = 2
        bloques.append(Bloque(contacto, "centro", tam=11, despues=30))
    if membrete and logo:
        if d.get("logo_posicion") == "debajo":
            bloques[-1].despues = 6
            bloques.append(Bloque("", "centro", despues=24, imagen=str(logo)))
        else:
            bloques.insert(0, Bloque("", "centro", despues=8, imagen=str(logo)))
    bloques += [Bloque(d.get("ciudad") or CIUDAD, "der", despues=0), Bloque(letras.fecha_larga(hoy), "der", despues=30),
                Bloque(_b(TIPOS[tipo].titulo), "centro", True, 13, 24)]
    return bloques


def _identidad(d: dict, nombre="nombre", cedula="cedula", genero="genero") -> str:
    g = d.get(genero, "M")
    texto = f"{_g(g, 'el señor', 'la señora')} {_b(d.get(nombre, ''))}"
    if d.get(cedula):
        texto += f", {_g(g, 'portador', 'portadora')} de la cédula de identidad y electoral No. {_b(d[cedula])}"
    return texto


def _firma_empresa(d: dict) -> list[Bloque]:
    lineas = [Bloque("Atentamente,", "just", despues=60), Bloque(LINEA_FIRMA, "izq", despues=0),
              Bloque(_b(d.get("firmante", "")), "izq", True, despues=0)]
    if d.get("cargo_firmante"):
        lineas.append(Bloque(d["cargo_firmante"], "izq", despues=0))
    lineas.append(Bloque(d.get("empresa", ""), "izq", despues=0))
    return lineas


def _firma_persona(d: dict, despedida="Atentamente,") -> list[Bloque]:
    lineas = [Bloque(despedida, "just", despues=60), Bloque(LINEA_FIRMA, "izq", despues=0),
              Bloque(_b(d.get("nombre", "")), "izq", True, despues=0)]
    if d.get("cedula"):
        lineas.append(Bloque(f"Cédula No. {d['cedula']}", "izq", despues=0))
    return lineas


def _para(d: dict) -> list[Bloque]:
    lineas = []
    if d.get("destinatario"):
        lineas.append(Bloque(_b(d["destinatario"]), "izq", True, despues=0))
    if d.get("cargo_destinatario"):
        lineas.append(Bloque(d["cargo_destinatario"], "izq", despues=0))
    lineas.append(Bloque(d.get("empresa", "") or "…", "izq", despues=18))
    saludo = "Distinguidos señores:"
    if d.get("destinatario"):
        saludo = _g(d.get("genero_destinatario", "M"), "Distinguido señor:", "Distinguida señora:")
    lineas.append(Bloque(_b(saludo), "just", True, despues=18))
    return lineas


def _expide(d: dict, para_fines=True) -> str:
    fines = ", para los fines que estime convenientes" if para_fines else ""
    return f"La presente carta se expide a solicitud de la parte interesada{fines}, {letras.fecha_legal(_hoy(d))}."


def _laboral(d: dict, verbo="labora", hasta="") -> str:
    tramo = f"desde {_b(letras.mes_anio(d.get('desde', '')))}"
    if hasta:
        tramo += f" hasta {_b(letras.mes_anio(hasta))}"
    return (f"Por medio de la presente hacemos constar que {_identidad(d)}, {verbo} en nuestra empresa "
            f"{_b(d.get('empresa', ''))} {tramo}, desempeñando el cargo de {_b(d.get('cargo', ''))}")


def bloques(tipo: str, d: dict, logo=None) -> list[Bloque]:
    g = d.get("genero", "M")
    saludo = Bloque(_b(f"{d.get('dirigida') or 'A quien pueda interesar'}:"), "just", True, despues=18)
    if tipo == "trabajo":
        p1 = _laboral(d)
        if d.get("salario"):
            s = Decimal(d["salario"])
            p1 += f", con un salario mensual de {_b(letras.monto_cifras(s))} ({letras.monto(s)})"
        cuerpo = [p1 + "."]
        if d.get("conducta"):
            cuerpo.append("Durante el tiempo que ha laborado con nosotros, ha demostrado responsabilidad, honestidad y "
                          "compromiso en el desempeño de sus funciones.")
        cuerpo.append(_expide(d))
        return _encabezado(tipo, d, True, logo) + [saludo] + _parrafos(cuerpo) + _firma_empresa(d)
    if tipo == "recomendacion":
        hasta = d.get("hasta", "")
        cuerpo = [_laboral(d, "laboró" if hasta else "labora", hasta) + ".",
                  f"Durante este tiempo ha demostrado ser una persona responsable, honesta, puntual y comprometida con "
                  f"su trabajo, por lo que {_g(g, 'lo', 'la')} recomendamos ampliamente para cualquier posición o "
                  f"actividad que desee realizar.",
                  _expide(d)]
        return _encabezado(tipo, d, True, logo) + [saludo] + _parrafos(cuerpo) + _firma_empresa(d)
    if tipo == "no_objecion":
        permiso = (f"Nuestra empresa no tiene objeción alguna en que {_g(g, 'el señor', 'la señora')} "
                   f"{_b(d.get('nombre', ''))} pueda {d.get('motivo', '').rstrip('.') or '…'}")
        if d.get("regreso"):
            permiso += f", reintegrándose a sus labores el {_b(letras.fecha_larga(date.fromisoformat(d['regreso'])))}"
        cuerpo = [_laboral(d) + ".", permiso + ".", _expide(d)]
        return _encabezado(tipo, d, True, logo) + [saludo] + _parrafos(cuerpo) + _firma_empresa(d)
    if tipo == "renuncia":
        ultimo = letras.fecha_larga(date.fromisoformat(d["ultimo_dia"])) if d.get("ultimo_dia") else "…"
        cuerpo = [f"Por medio de la presente les comunico mi decisión de renunciar de manera voluntaria al cargo de "
                  f"{_b(d.get('cargo', ''))} que desempeño en {_b(d.get('empresa', ''))}, siendo mi último día de "
                  f"trabajo el {_b(ultimo)}."]
        if d.get("motivo"):
            cuerpo.append(primera_mayuscula(d["motivo"]))
        cuerpo.append("Agradezco la oportunidad que me brindaron de formar parte de este equipo, así como el apoyo "
                      "recibido durante este tiempo.")
        return _encabezado(tipo, d, False) + _para(d) + _parrafos(cuerpo) + _firma_persona(d)
    if tipo == "vacaciones":
        inicio = letras.fecha_larga(date.fromisoformat(d["inicio"])) if d.get("inicio") else "…"
        fin = letras.fecha_larga(date.fromisoformat(d["fin"])) if d.get("fin") else "…"
        dias = f" correspondientes a {_b(d['dias'] + ' días laborables')}" if d.get("dias") else ""
        quien = f"yo, {_b(d.get('nombre', ''))}"
        if d.get("cedula"):
            quien += f", {_g(g, 'portador', 'portadora')} de la cédula de identidad y electoral No. {_b(d['cedula'])}"
        cuerpo = [f"Por medio de la presente, {quien}, quien desempeña el cargo de {_b(d.get('cargo', ''))} en "
                  f"{_b(d.get('empresa', ''))}, solicito formalmente el disfrute de mis vacaciones{dias} desde el "
                  f"{_b(inicio)} hasta el {_b(fin)}, ambos inclusive.",
                  "Me comprometo a dejar mis tareas organizadas y a reintegrarme a mis labores al término del período "
                  "indicado.",
                  "Agradezco de antemano su atención."]
        return _encabezado(tipo, d, False) + _para(d) + _parrafos(cuerpo) + _firma_persona(d, "Atentamente,")
    if tipo == "poder":
        ga = d.get("genero_apoderado", "M")
        nacionalidad = d.get("nacionalidad") or _g(g, "dominicano", "dominicana")
        cuerpo = [f"Yo, {_b(d.get('nombre', ''))}, {nacionalidad}, mayor de edad, {_g(g, 'portador', 'portadora')} de "
                  f"la cédula de identidad y electoral No. {_b(d.get('cedula', ''))}, {_g(g, 'domiciliado', 'domiciliada')} "
                  f"en {d.get('domicilio') or '…'}, por medio del presente documento otorgo poder amplio y suficiente "
                  f"{_g(ga, 'al señor', 'a la señora')} {_b(d.get('apoderado', ''))}, {_g(ga, 'portador', 'portadora')} "
                  f"de la cédula de identidad y electoral No. {_b(d.get('cedula_apoderado', ''))}, para que en mi "
                  f"nombre y representación pueda {d.get('facultad', '').rstrip('.') or '…'}.",
                  f"Doy por bueno y válido todo lo que {_g(ga, 'mi apoderado', 'mi apoderada')} realice en virtud del "
                  f"presente poder.",
                  f"Hecho y firmado en {(d.get('ciudad') or CIUDAD).split(',')[0]}, {letras.fecha_legal(_hoy(d))}."]
        titulo = [Bloque(_b(TIPOS[tipo].titulo), "centro", True, 13, 30)]
        return titulo + _parrafos(cuerpo) + _firma_persona(d, "")[1:]
    raise KeyError(tipo)


def _parrafos(textos: list[str]) -> list[Bloque]:
    bloques_ = [Bloque(t) for t in textos]
    bloques_[-1].despues = 30
    return bloques_


def contexto(tipo: str, d: dict) -> dict:
    """Variables para las plantillas Word del dueño."""
    g = d.get("genero", "M")
    s = Decimal(d["salario"]) if d.get("salario") else None
    hoy = _hoy(d)
    cuerpo = [b.plano for b in bloques(tipo, d) if b.alinear == "just" and len(b.plano) > 60]
    return {**d, "el_senor": _g(g, "el señor", "la señora"), "portador": _g(g, "portador", "portadora"),
            "salario_cifras": letras.monto_cifras(s) if s else "", "salario_letras": letras.monto(s) if s else "",
            "fecha_larga": letras.fecha_larga(hoy), "fecha_legal": letras.fecha_legal(hoy),
            "desde_texto": letras.mes_anio(d.get("desde", "")), "hasta_texto": letras.mes_anio(d.get("hasta", "")),
            "titulo": TIPOS[tipo].titulo, "parrafos": cuerpo}
