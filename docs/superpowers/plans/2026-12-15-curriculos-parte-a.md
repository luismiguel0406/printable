# Currículums parte A Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans.

**Goal:** Formulario de currículum con vista previa en vivo en 3 plantillas, guardado por cliente, imprimir y PDF.
**Architecture:** App `curriculos`: `datos.py` (limpiar el POST → dict), `plantillas.py` (render HTML), `pdf.py` (Edge/Chrome `--print-to-pdf`), vistas y plantillas Django; fuentes OFL en `static/fonts/cv`.
**Spec:** docs/superpowers/specs/2026-12-15-curriculos-design.md

## Global Constraints
- Hoja carta 8.5×11 in (816×1056 px CSS). Secciones vacías no se muestran. Todo texto escapado.
- Sin internet: fuentes locales; PDF con el navegador instalado (Edge en Windows).

## Review Focus
- Filas vacías en experiencia/estudios → no aparecen en la hoja.
- Texto con `<script>` en cualquier campo → escapado en la vista previa y el PDF.
- Sin navegador para PDF → mensaje claro, el currículum queda guardado.
- PDF de más de una hoja → aviso, se puede imprimir igual.
- Foto que no es imagen → error, se conserva lo demás.

### Task 1: datos + plantillas — `curriculos/datos.py` `limpiar(post) -> dict`, `vacio() -> dict`; `curriculos/plantillas.py` `PLANTILLAS`, `render(datos, plantilla, foto_url="") -> str`.
### Task 2: modelo + vistas (lista/buscar, nuevo, editar, vista previa POST, foto) + menú.
### Task 3: PDF + Enviar a Imprimir + Descargar PDF — `curriculos/pdf.py` `html_a_pdf(html: str, destino: Path) -> int` (páginas), `ErrorPDF`.
