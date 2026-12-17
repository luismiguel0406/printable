# Currículums — diseño

## Por qué
Luis hace currículums en el negocio. Quiere cargar los datos del cliente una vez y que salgan al instante en una
plantilla lista para imprimir, sin teclear todo: el cliente suele mandar notas de voz o texto por WhatsApp.

## Decisiones de Luis
- Sin IA en línea por ahora: todo funciona sin internet.
- Sin micrófono: los audios de WhatsApp (u otros) se arrastran al sistema; también texto pegado.
- Todo se puede editar a mano siempre.
- Las 3 plantillas mostradas (Clásica, Moderna, Destacada) quedan así.
- Puede subir sus propias plantillas (Word con marcas).

## Objetivos / no objetivos
- Objetivo: currículum de una hoja carta, vista previa en vivo, imprimir (cobro normal) o descargar PDF,
  guardado por cliente para actualizarlo otro día.
- No objetivo: que Printable reparta texto libre en secciones (eso pediría IA); copiar un diseño desde una
  imagen; leer WhatsApp directamente.
- Anti-objetivo: que el operador dependa de internet o de un servicio pagado para terminar un currículum.

## Enfoques considerados
- Origen de datos: (1) solo formulario; (2) formulario + panel de transcripción local — **elegido**;
  (3) entrevista guiada con micrófono — descartada (no hay micrófono), se puede sumar luego.
- Plantillas propias: (a) **Word con marcas (docxtpl) — elegido**, Printable ya convierte Word→PDF;
  (b) HTML — demasiado técnico para el día a día; (c) copiar de una imagen — imposible sin IA.
- PDF de las plantillas de fábrica: (a) **Edge/Chrome sin ventana (`--print-to-pdf`)** — elegido, mismo
  render que la vista previa, Edge viene con Windows; (b) PyMuPDF Story — no soporta grid/flex.

## Diseño
### Parte A — Formulario, plantillas de fábrica e impresión
- App `curriculos`. `Curriculum`: cliente (nombre, teléfono opcional), `datos` (JSON), plantilla elegida,
  foto opcional, fechas, usuario.
- `datos`: nombre, puesto, telefono, correo, direccion, nacimiento, perfil; experiencia[] {puesto, empresa,
  fechas, logros (una línea por logro)}; estudios[] {titulo, institucion, fechas}; habilidades[]; idiomas[]
  {idioma, nivel}; referencias[] {nombre, empresa, telefono}. Secciones vacías no se muestran.
- Pantalla «Currículums» (menú lateral): lista con buscador por nombre o teléfono, «Nuevo».
- Editor: formulario por secciones (agregar/quitar filas) a la izquierda; a la derecha vista previa en vivo
  de la hoja carta con botones Plantilla 1 · 2 · 3. Guardar; «Enviar a Imprimir» (va a Imprimir como un
  archivo más, se cobra como cualquier impresión); «Descargar PDF». Aviso si el PDF pasa de una hoja.
- Plantillas de fábrica como plantillas Django con fuentes libres (OFL) incluidas en `static`.
- Sin foto: iniciales en Moderna y Destacada; Clásica no lleva foto.

### Parte B — Audios y texto de WhatsApp
- En el editor, panel «Llenar desde audio o texto»: arrastrar uno o varios audios (.opus .ogg .mp3 .m4a .wav)
  o pegar texto. Transcripción local con faster-whisper (modelo «small», int8, CPU), en segundo plano, con
  progreso «Transcribiendo 2 de 3…». Cada audio aparece con su nombre como título, en orden.
- Correo, teléfono y fechas detectados se ofrecen para colocar con un clic. Para lo demás: seleccionar texto
  y tocar «Poner en el campo» (va al último campo enfocado).
- Los audios se borran a los 2 días; el texto queda con el currículum. El modelo viene en el instalador.

### Parte C — Plantillas propias en Word
- Currículums → Plantillas: subir .docx con nombre. Validación de marcas al subir (marca desconocida → error
  con su nombre). Word de ejemplo descargable y lista de marcas en pantalla.
- Al usarla: se llena con docxtpl, se convierte con la conversión Word→PDF existente; vista previa de la
  primera hoja como imagen (tarda unos segundos); descargar PDF o el Word ya lleno.

## Queda al constructor
Estilo del editor siguiendo Printable; mensajes en el tono de las otras pantallas; cómo se reordenan filas.

## Anexo (2026-12-16): Printable decide si es «Hacer» o «Actualizar»

Aprobado por Luis. El empleado nunca elige el tipo: ve «Servicio de currículum — RD$ X» y el botón Cobrar
(más «Lo trajo hecho» solo cuando el documento no se reconoce). El tipo se ve solo en el Historial y el correo.

Reglas (`curriculos/identificar.py`), para todo documento que parece currículum o trae la referencia:
1. Mismo texto ya pagado (huella del texto de un PDF sellado o de un documento cobrado, cobro vigente) → sin cobro.
2. Trae la referencia (ID firmado; PDF: palabras clave o texto invisible; Word: palabras clave del archivo) y el
   nombre, teléfono o correo de ese currículum aparecen en el documento → esa persona. Si la referencia es de otra
   persona se ignora (alguien usó un archivo ajeno de base) y se sigue como si no la trajera, pero queda «reconocido».
3. Sin referencia válida: primer teléfono o primer correo del documento, o el nombre de un currículum de Printable en
   las primeras líneas → esa persona.
4. Persona con cobro vigente: si el último fue hoy → sin cobro (los cambios del día van incluidos); si no → Actualizar.
   Persona sin cobros, o nadie → Hacer.
5. «Lo trajo hecho» solo si no hay referencia, ni persona en el historial, ni autor de la PC del negocio (el dueño
   siempre puede). El tipo se recalcula al cobrar (por si el mismo documento se cobró mientras tanto).
Cada cobro de un documento externo guarda su primer teléfono/correo y la huella del texto.
