"""Marca de agua de la vista previa: un currículum o una carta sin cobrar no sirve de nada en una captura o una foto.

Solo va en la vista previa del editor; el PDF y el Word (que ya exigen el cobro) salen limpios.
"""
from urllib.parse import quote

ID = "marca-sin-cobrar"
TEXTO = "VISTA PREVIA — SIN COBRAR"

_SVG = f"""<svg xmlns="http://www.w3.org/2000/svg" width="460" height="300">
<text x="230" y="150" text-anchor="middle" dominant-baseline="middle" transform="rotate(-32 230 150)"
 font-family="Arial, Helvetica, sans-serif" font-size="30" font-weight="700" letter-spacing="2"
 fill="rgb(190,30,45)" fill-opacity="0.28">{TEXTO}</text></svg>"""
_FONDO = "data:image/svg+xml;charset=utf-8," + quote(" ".join(_SVG.split()))

CAPA = (f'<div id="{ID}" aria-hidden="true" data-texto="{TEXTO}" style="position:fixed;inset:0;z-index:2147483647;pointer-events:none;'
        f'user-select:none;background-image:url(&quot;{_FONDO}&quot;);background-repeat:repeat;background-position:center"></div>')


def marcar(html: str) -> str:
    if f'id="{ID}"' in html:
        return html
    fin = html.lower().rfind("</body>")
    return html[:fin] + CAPA + html[fin:] if fin != -1 else html + CAPA
