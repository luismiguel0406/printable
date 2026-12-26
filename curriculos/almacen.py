"""Los currículums viven en la carpeta de documentos: Currículums\\<Nombre> (<CÓDIGO>)\\.

datos.json = lo del formulario y la plantilla · foto.jpg · audios\\ + audios.json = audios de WhatsApp y su texto.
En la base de datos de Printable solo quedan los cobros (con el código del currículum).
"""

import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from django.urls import reverse
from django.utils import timezone

from documentos.carpeta import Coleccion, candado, nombre_valido  # noqa: F401
from documentos.documento import Documento

from .datos import vacio

CURRICULOS = Coleccion("Currículums")


class Foto:
    """Lo que las pantallas usan de la foto: si hay, su ruta y su dirección."""

    def __init__(self, cv: "Curriculum"):
        self.cv = cv

    def __bool__(self):
        return bool(self.cv.foto_archivo and self.path and Path(self.path).exists())

    @property
    def path(self) -> str:
        carpeta = self.cv.carpeta
        return str(carpeta / self.cv.foto_archivo) if carpeta and self.cv.foto_archivo else ""

    @property
    def url(self) -> str:
        version = int(Path(self.path).stat().st_mtime) if self else 0
        return f"{reverse('curriculos:foto', args=[self.cv.pk])}?v={version}"


class Curriculum(Documento):
    COLECCION = CURRICULOS
    PROPIOS = {"cliente": "cliente", "telefono": "telefono", "foto_archivo": "foto"}
    PLANTILLA = "clasica"
    COBRO, CAMPO_COBRO = "curriculos.CobroCurriculum", "curriculum_codigo"
    NO_ESTA = "Ese currículum ya no está en la carpeta de documentos."
    datos_vacios = staticmethod(vacio)

    def __init__(self, pk="", cliente="", telefono="", foto_archivo="", **comunes):
        super().__init__(pk, **comunes)
        self.cliente, self.telefono, self.foto_archivo = cliente, telefono, foto_archivo

    def __str__(self):
        return self.cliente

    @property
    def titulo(self) -> str:
        return self.cliente or "Sin nombre"

    @property
    def foto(self) -> Foto:
        return Foto(self)

    def get_plantilla_display(self) -> str:
        from .views import opciones_plantilla

        return opciones_plantilla().get(self.plantilla, "Clásica")

    # --- foto ----------------------------------------------------------------------------------------------------
    def poner_foto(self, archivo) -> None:
        self.save()  # que exista la carpeta
        self.quitar_foto(guardar=False)
        ext = Path(getattr(archivo, "name", "foto.jpg")).suffix.lower()
        self.foto_archivo = f"foto{ext if ext in ('.jpg', '.jpeg', '.png', '.webp') else '.jpg'}"
        with open(self.carpeta / self.foto_archivo, "wb") as f:
            for trozo in archivo.chunks():
                f.write(trozo)
        self.save()

    def quitar_foto(self, guardar: bool = True) -> None:
        if self.foto_archivo and self.carpeta:
            (self.carpeta / self.foto_archivo).unlink(missing_ok=True)
        self.foto_archivo = ""
        if guardar:
            self.save()


obtener, obtener_o_404 = Curriculum.obtener, Curriculum.obtener_o_404
todos, crear = Curriculum.todos, Curriculum.crear


# --- audios de WhatsApp y texto pegado ---------------------------------------------------------------------------
@dataclass
class Transcripcion:
    pk: int
    tipo: str = "audio"           # audio | texto
    nombre: str = ""
    archivo: str = ""             # dentro de audios\
    orden: int = 0
    estado: str = "pendiente"     # pendiente | procesando | listo | error
    texto: str = ""
    error: str = ""
    creado: str = field(default_factory=lambda: timezone.now().isoformat())
    reintentar: str = ""          # en espera (sin internet, sin saldo…): no antes de esta hora

    def ruta(self, codigo: str) -> Path | None:
        carpeta = CURRICULOS.ruta(codigo)
        if not carpeta or not self.archivo or self.archivo in (".", "..") or re.search(r'[\\/:]', self.archivo):
            return None  # audios.json es un archivo que cualquiera puede editar: solo un nombre, nunca una ruta
        return carpeta / "audios" / self.archivo


def transcripciones(codigo: str) -> list[Transcripcion]:
    filas = CURRICULOS.leer_json(codigo, "audios.json", []) or []
    return sorted((Transcripcion(**f) for f in filas if isinstance(f, dict)), key=lambda t: (t.orden, t.pk))


def _guardar_transcripciones(codigo: str, lista: list[Transcripcion]) -> None:
    CURRICULOS.escribir_json(codigo, "audios.json", [asdict(t) for t in lista])


def cambiar_transcripciones(codigo: str, cambio) -> None:
    """Lee, cambia y guarda audios.json sin pisar lo que hace el hilo que transcribe."""
    with candado(f"audios:{codigo}"):
        lista = transcripciones(codigo)
        cambio(lista)
        _guardar_transcripciones(codigo, lista)


def agregar_audio(cv: Curriculum, archivo, nombre: str) -> None:
    import uuid

    carpeta = cv.carpeta / "audios"
    carpeta.mkdir(parents=True, exist_ok=True)
    seguro = "".join(c for c in nombre if c.isalnum() or c in ".-") or "audio"
    guardado = f"{uuid.uuid4().hex[:8]}_{seguro}"
    with open(carpeta / guardado, "wb") as f:
        for trozo in archivo.chunks():
            f.write(trozo)

    def agregar(lista):
        lista.append(Transcripcion(pk=max((t.pk for t in lista), default=0) + 1, nombre=nombre, archivo=guardado,
                                   orden=max((t.orden for t in lista), default=0) + 1))
    cambiar_transcripciones(cv.pk, agregar)


def agregar_texto(cv: Curriculum, texto: str, nombre: str = "Texto pegado") -> None:
    def agregar(lista):
        lista.append(Transcripcion(pk=max((t.pk for t in lista), default=0) + 1, tipo="texto", nombre=nombre,
                                   orden=max((t.orden for t in lista), default=0) + 1, estado="listo", texto=texto))
    cambiar_transcripciones(cv.pk, agregar)


def quitar_transcripcion(cv: Curriculum, pk: int) -> bool:
    quitado = []

    def quitar(lista):
        for t in list(lista):
            if t.pk == pk:
                if ruta := t.ruta(cv.pk):
                    ruta.unlink(missing_ok=True)
                lista.remove(t)
                quitado.append(t)
    cambiar_transcripciones(cv.pk, quitar)
    return bool(quitado)


def actualizar_transcripcion(codigo: str, pk: int, **campos) -> None:
    def cambiar(lista):
        for t in lista:
            if t.pk == pk:
                for k, v in campos.items():
                    setattr(t, k, v)
    cambiar_transcripciones(codigo, cambiar)


def audios_pendientes() -> list[tuple[str, Transcripcion]]:
    pendientes = []
    for codigo, _d in CURRICULOS.listar():
        pendientes += [(codigo, t) for t in transcripciones(codigo) if t.tipo == "audio" and t.estado in ("pendiente", "procesando")]
    return sorted(pendientes, key=lambda p: (p[1].creado, p[1].orden))
