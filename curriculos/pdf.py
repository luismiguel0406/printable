"""HTML → PDF con Edge (viene con Windows) o Chrome, sin ventana. Mismo dibujo que la vista previa."""

import shutil
import subprocess
import tempfile
from pathlib import Path

import fitz

RUTAS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
]


class ErrorPDF(Exception):
    pass


def buscar_navegador() -> str | None:
    for r in RUTAS:
        if Path(r).exists():
            return r
    for nombre in ("msedge", "google-chrome", "chromium", "chromium-browser", "chrome"):
        if encontrado := shutil.which(nombre):
            return encontrado
    return None


def html_a_pdf(html: str, destino: Path) -> int:
    """Escribe el PDF en `destino` y devuelve cuántas hojas tiene."""
    navegador = buscar_navegador()
    if not navegador:
        raise ErrorPDF("No encontré Edge ni Chrome para crear el PDF.")
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        pagina = Path(tmp) / "cv.html"
        pagina.write_text(html, encoding="utf-8")
        comando = [navegador, "--headless=new", "--disable-gpu", "--no-sandbox", "--no-first-run",
                   "--allow-file-access-from-files", f"--user-data-dir={Path(tmp) / 'perfil'}",
                   "--no-pdf-header-footer", "--virtual-time-budget=4000",
                   f"--print-to-pdf={destino}", pagina.as_uri()]
        try:
            subprocess.run(comando, capture_output=True, timeout=90,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.TimeoutExpired) as e:
            raise ErrorPDF(f"No se pudo crear el PDF ({e}).") from e
    if not destino.exists() or destino.stat().st_size == 0:
        raise ErrorPDF("El navegador no creó el PDF. Intenta otra vez.")
    with fitz.open(destino) as doc:
        return doc.page_count
