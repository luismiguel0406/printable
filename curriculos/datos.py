"""Del formulario (POST) a los datos del currículum: filas en orden, sin filas vacías y textos acotados."""

import re

CAMPOS = {"nombre": 80, "puesto": 80, "telefono": 40, "correo": 80, "direccion": 120, "nacimiento": 30, "perfil": 900}
LISTAS = {
    "experiencia": ("exp", {"puesto": 80, "empresa": 80, "fechas": 40, "logros": 900}),
    "estudios": ("est", {"titulo": 120, "institucion": 100, "fechas": 40}),
    "idiomas": ("idi", {"idioma": 40, "nivel": 40}),
    "referencias": ("ref", {"nombre": 80, "empresa": 80, "telefono": 40}),
}
MAX_FILAS, MAX_HABILIDADES = 8, 20


def vacio() -> dict:
    return {**{k: "" for k in CAMPOS}, **{k: [] for k in LISTAS}, "habilidades": []}


def _texto(valor, largo: int) -> str:
    return " ".join(str(valor or "").split())[:largo]


def limpiar(post) -> dict:
    d = vacio()
    for campo, largo in CAMPOS.items():
        d[campo] = _texto(post.get(campo), largo) if campo != "perfil" else str(post.get(campo) or "").strip()[:largo]
    for lista, (prefijo, campos) in LISTAS.items():
        indices = sorted({int(m.group(1)) for k in post.keys() if (m := re.fullmatch(rf"{prefijo}-(\d+)-\w+", k))})
        for i in indices:
            fila = {}
            for campo, largo in campos.items():
                valor = post.get(f"{prefijo}-{i}-{campo}", "")
                if campo == "logros":
                    fila[campo] = [_texto(l, 200) for l in str(valor)[:largo].splitlines() if l.strip()][:8]
                else:
                    fila[campo] = _texto(valor, largo)
            if any(fila.values()):
                d[lista].append(fila)
        d[lista] = d[lista][:MAX_FILAS]
    d["habilidades"] = [h for h in (_texto(x, 40) for x in re.split(r"[,\n]", str(post.get("habilidades") or ""))) if h][:MAX_HABILIDADES]
    return d


def iniciales(nombre: str) -> str:
    return "".join(p[0] for p in nombre.split()[:2]).upper()
