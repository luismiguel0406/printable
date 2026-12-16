"""Plantillas propias en Word: revisar sus marcas, llenarlas y pasarlas a PDF o imagen."""

import base64
import importlib.util
import sys
import tempfile
from pathlib import Path

import fitz

PERMITIDAS = {"nombre", "puesto", "telefono", "correo", "direccion", "nacimiento", "perfil",
              "experiencia", "estudios", "habilidades", "idiomas", "referencias", "foto"}


class ErrorPlantilla(Exception):
    pass


def hay_word() -> bool:
    return sys.platform == "win32" and importlib.util.find_spec("win32com") is not None


def _abrir(ruta: Path):
    from docxtpl import DocxTemplate

    try:
        return DocxTemplate(str(ruta))
    except Exception as e:  # no es un .docx (zip) válido
        raise ErrorPlantilla("El archivo no es un documento de Word (.docx) válido.") from e


def validar(ruta: Path) -> list[str]:
    """Marcas desconocidas (lista vacía = todo bien). Lanza ErrorPlantilla si la plantilla no se puede leer."""
    tpl = _abrir(ruta)
    try:
        usadas = tpl.get_undeclared_template_variables()
    except ErrorPlantilla:
        raise
    except Exception as e:
        raise ErrorPlantilla(f"Hay una marca mal cerrada o escrita en la plantilla ({str(e)[:120]}).") from e
    return sorted(set(usadas) - PERMITIDAS)


def llenar(ruta: Path, datos: dict, foto: Path | None, destino: Path, ref: str = "") -> Path:
    from docx.shared import Mm
    from docxtpl import InlineImage

    tpl = _abrir(ruta)
    tpl.init_docx()
    contexto = {**datos, "foto": InlineImage(tpl, str(foto), width=Mm(32)) if foto else ""}
    try:
        tpl.render(contexto, autoescape=True)
    except Exception as e:
        raise ErrorPlantilla(f"No se pudo llenar la plantilla ({str(e)[:120]}).") from e
    _cambiar_fotos(tpl.docx, foto)
    tpl.docx.core_properties.keywords = ref
    destino.parent.mkdir(parents=True, exist_ok=True)
    tpl.save(str(destino))
    return destino


def _imagen_para(foto: Path | None, ancho: int, alto: int, formato: str) -> bytes:
    """La foto del cliente recortada a la proporción del hueco; sin foto, una silueta neutra."""
    import io

    from PIL import Image, ImageDraw, ImageOps

    proporcion = (ancho / alto) if ancho and alto else 1
    if foto:
        im = ImageOps.exif_transpose(Image.open(foto)).convert("RGB")
        w, h = im.size
        if w / h > proporcion:
            nuevo = int(h * proporcion)
            im = im.crop(((w - nuevo) // 2, 0, (w - nuevo) // 2 + nuevo, h))
        else:
            nuevo = int(w / proporcion)
            im = im.crop((0, (h - nuevo) // 2, w, (h - nuevo) // 2 + nuevo))
        im.thumbnail((900, 900))
    else:
        lado = 600
        im = Image.new("RGB", (lado, int(lado / proporcion)), (214, 226, 238))
        d = ImageDraw.Draw(im)
        W, H = im.size
        d.ellipse((W * .34, H * .2, W * .66, H * .52), fill=(168, 189, 211))
        d.ellipse((W * .18, H * .56, W * .82, H * 1.2), fill=(168, 189, 211))
    salida = io.BytesIO()
    im.save(salida, "PNG" if formato == "png" else "JPEG", quality=90)
    return salida.getvalue()


def _cambiar_fotos(documento, foto: Path | None) -> None:
    """Toda imagen cuyo texto alternativo (o nombre) sea «foto» se cambia por la foto del cliente."""
    from docx.oxml.ns import qn

    cuerpo = documento.part.element
    for doc_pr in cuerpo.iter(qn("wp:docPr")):
        if "foto" not in {(doc_pr.get("descr") or "").strip().lower(), (doc_pr.get("name") or "").strip().lower()}:
            continue
        dibujo = doc_pr.getparent()
        ext = dibujo.find(qn("wp:extent"))
        ancho, alto = (int(ext.get("cx")), int(ext.get("cy"))) if ext is not None else (1, 1)
        # sube hasta el run para incluir la versión alternativa (VML) que Word guarda en mc:Fallback
        run = dibujo
        while run is not None and run.tag != qn("w:r"):
            run = run.getparent()
        ids = set()
        for el in (run if run is not None else dibujo).iter():
            for atributo in (qn("r:embed"), qn("r:id")):
                if el.get(atributo) and (el.tag.endswith("}blip") or el.tag.endswith("}imagedata")):
                    ids.add(el.get(atributo))
        for rid in ids:
            parte = documento.part.related_parts.get(rid)
            if parte is None or "image" not in parte.content_type:
                continue
            formato = "png" if parte.content_type.endswith("png") else "jpeg"
            parte._blob = _imagen_para(foto, ancho, alto, formato)


def a_pdf(docx: Path, carpeta: Path) -> Path:
    from trabajos.conversion import ArchivoNoValido, convertir_word_a_pdf

    try:
        return convertir_word_a_pdf(docx, carpeta)
    except ArchivoNoValido as e:
        raise ErrorPlantilla(str(e)) from e


def vista_png(ruta: Path, datos: dict, foto: Path | None) -> str:
    """HTML con la primera hoja como imagen, para la vista previa del editor."""
    with tempfile.TemporaryDirectory() as tmp:
        lleno = llenar(ruta, datos, foto, Path(tmp) / "vista.docx")
        pdf = a_pdf(lleno, Path(tmp))
        with fitz.open(pdf) as doc:
            hojas = doc.page_count
            png = doc[0].get_pixmap(dpi=110).tobytes("png")
    aviso = f'<div style="position:absolute;top:8px;right:8px;background:#b3261e;color:#fff;font:600 14px sans-serif;padding:4px 10px;border-radius:6px">{hojas} hojas</div>' if hojas > 1 else ""
    return (f'<!DOCTYPE html><html><body style="margin:0;background:#fff" data-hojas="{hojas}">' + aviso +
            f'<img src="data:image/png;base64,{base64.b64encode(png).decode()}" style="width:816px;display:block" alt="Vista previa"></body></html>')
