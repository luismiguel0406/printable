"""Los estilos y programas de las pantallas van en archivos aparte, no repetidos dentro de cada página."""

import mimetypes
import re
from pathlib import Path

import pytest
from django.urls import reverse

RAIZ = Path(__file__).resolve().parent.parent


@pytest.mark.django_db
def test_los_archivos_llevan_la_version(client, monkeypatch):
    """Sin la versión en la dirección, después de actualizar el navegador seguiría con los estilos viejos."""
    from config import contexto

    monkeypatch.setattr(contexto, "version_actual", lambda: "1.0.99")
    contexto.version_estaticos.cache_clear()
    try:
        editor, consolas = (client.get(reverse(u)).content.decode() for u in ("curriculos:nuevo", "consolas:lista"))
    finally:
        contexto.version_estaticos.cache_clear()
    for archivo in ("css/printable.css", "css/editor-cv.css", "js/editor-cv.js"):
        assert f'/static/{archivo}?v=1.0.99"' in editor
    assert '/static/js/consolas.js?v=1.0.99"' in consolas


@pytest.mark.django_db
def test_la_entrada_tambien_trae_los_estilos(client):
    client.logout()
    assert "/static/css/printable.css?v=" in client.get("/entrar/").content.decode()


def test_los_estilos_no_dependen_del_registro_de_windows():
    """Con «nosniff», un .css servido con otro tipo se ignora y Printable saldría sin estilos."""
    import config.views  # noqa: F401

    assert mimetypes.guess_type("printable.css")[0] == "text/css"
    assert mimetypes.guess_type("editor-cv.js")[0] == "text/javascript"


def test_los_archivos_que_piden_los_estilos_existen():
    for css in (RAIZ / "static" / "css").glob("*.css"):
        texto = css.read_text("utf-8")
        assert "{{" not in texto and "{%" not in texto  # un archivo fijo no pasa por las plantillas
        for ruta in re.findall(r'url\("([^"#:]+)"\)', texto):
            assert (css.parent / ruta).resolve().is_file(), ruta
    for js in (RAIZ / "static" / "js").glob("*.js"):
        if ".min." not in js.name:
            assert "{% " not in js.read_text("utf-8"), js.name
