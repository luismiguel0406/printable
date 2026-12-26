# Revisión de seguridad — Printable (1 de diciembre de 2026)

**Alcance:** el código de la rama `feat/caja-por-dia`, que incluye todo `main`, el escáner y las ventas por día; el instalador; y cómo queda Windows después de instalar.

**Modelo de amenaza:** una sola PC del negocio, con el dueño (administrador de Windows y de Printable) y empleados (cuenta estándar de Windows y usuario de Printable sin permisos de dueño). Clientes que traen archivos en USB o por WhatsApp. Printable no está expuesto a internet.

## Hallazgos

| # | Gravedad | Hallazgo | Arreglo propuesto |
|---|---|---|---|
| 1 | **Alta** | **Un archivo de Word del cliente puede ejecutar macros.** Los `.doc` se convierten a PDF abriéndolos con Microsoft Word por automatización, y Word, cuando lo abre otro programa, **permite macros por defecto**. Un `.doc` con una macro de autoarranque (algo común en virus que llegan por USB) se ejecutaría con el usuario de Windows que esté en la PC, que puede ser el tuyo, de administrador. | Forzar `AutomationSecurity = 3` (macros desactivadas siempre) antes de abrir el documento y abrirlo sin reparar ni confirmar conversiones. |
| 2 | **Alta** | **Se puede saltar el vigilante con el nombre del documento.** El vigilante deja pasar cualquier trabajo cuyo nombre empiece por `Printable#<número> ` si ese número se imprimió en las últimas 2 horas. Un empleado puede guardar su archivo como `Printable#57 cualquier cosa.docx`, imprimirlo directo a la Epson y no lo cancela nadie. La auditoría tampoco lo marca, porque usa la misma regla. | Anotar el **número de trabajo que Windows asigna** al imprimir desde Printable (`StartDoc` lo devuelve) y permitir **solo ese trabajo, en esa impresora, una vez**. La auditoría usa el mismo dato: el evento 307 trae ese número. |
| 3 | **Media** | **La base de datos la puede modificar cualquier usuario de Windows.** Para que la app corra en la cuenta estándar, `C:\ProgramData\Printable` tiene permiso de escritura para el grupo Usuarios. Ahí están `db.sqlite3` y `.clave_secreta`. Con un programa como «DB Browser for SQLite», que no necesita instalarse, un empleado podría hacerse dueño en Printable, borrar las alertas o cambiar precios y ventas. | A corto plazo: copia diaria de la base de datos a una carpeta que solo tú puedas leer y escribir, para tener con qué comparar. De fondo: mover el servidor web a la cuenta SYSTEM, como el vigilante, con un ayudante en la sesión del usuario para los diálogos del driver y el Explorador, y dejar escribibles para Usuarios solo `entrada` y `escaneos`. Es un cambio grande: se decide aparte. |
| 4 | **Media** | **Sesión del dueño abierta en la PC compartida.** La sesión dura 2 semanas y no se cierra con el navegador. Si entras como dueño y no pulsas «Salir», el siguiente que use la PC tiene tus permisos. | Para el dueño: cerrar la sesión tras **15 minutos sin uso** y al cerrar el navegador. Para empleados: al cerrar el navegador. |
| 5 | **Media** | **Sin límite de intentos al entrar.** Un empleado con tiempo puede probar contraseñas del dueño sin freno. | Bloquear el usuario 5 minutos tras 5 intentos fallidos. |
| 6 | **Media** | **Documentos de clientes guardados para siempre.** Los archivos subidos (`media/trabajos`) y los escaneos (`escaneos`) no se borran nunca, y suelen ser cédulas, actas o contratos. Si la PC se pierde, se daña o alguien copia la carpeta, quedan expuestos. | Borrar automáticamente los archivos de más de **30 días** (el historial de ventas se queda) y dejar el plazo configurable. |
| 7 | Baja | Dependencias sin versión fija (`Django>=5.2,<6`, `Pillow>=11`, …): cada instalador puede traer versiones distintas. | Fijar versiones exactas en un `requirements.lock` y revisarlas cada cierto tiempo. |
| 8 | Baja | El instalador no está firmado: Windows SmartScreen avisa al ejecutarlo. | Opcional: certificado de firma de código (tiene costo). |

## Arreglado (rama `fix/seguridad`)

- **#1** — Word abre los documentos con las macros siempre desactivadas (`AutomationSecurity = 3`), sin reparar ni confirmar conversiones (`trabajos/word_a_pdf.py`).
- **#2** — Al imprimir, Printable guarda el número de trabajo que Windows le da y la impresora (`Trabajo.id_cola`, `impresora_cola`). El vigilante y la auditoría solo dejan pasar ese número en esa impresora; un documento con el nombre copiado se cancela y queda en la auditoría. Durante el primer minuto, antes de que el número se guarde, el propio trabajo no se cancela.
- **#4** — Las sesiones se cierran con el navegador y duran como mucho 12 horas. La del dueño se cierra tras 15 minutos sin uso; los refrescos automáticos de la bandeja y las consolas no cuentan como uso (`config/sesion.py`).
- **#5** — 5 claves equivocadas bloquean ese usuario 5 minutos, aunque luego pongan la correcta (`config/entrar.py`). No se anota en la auditoría.
- **#6** — El vigilante borra una vez al día los archivos de clientes de más de 30 días (`DIAS_RETENCION`): subidos, PDF preparados, páginas escaneadas y la carpeta Escaneos. Las ventas y el historial se quedan (`config/retencion.py`).

## Lo que está bien

- El servidor solo escucha en **127.0.0.1**, así que nadie de la red ni del Wi-Fi puede entrar. `ALLOWED_HOSTS` está limitado y `DEBUG` está apagado por defecto.
- **Todo pide sesión** (`LoginRequiredMiddleware`), y lo de dinero y configuración es **solo del dueño** (`solo_dueno`), protegido en el servidor y no solo escondido en la pantalla.
- **CSRF** activo en todos los formularios y en htmx.
- **Sin SQL armado a mano** ni `shell=True`: todo pasa por el ORM, y los comandos se llaman con listas de argumentos.
- Las plantillas escapan el texto. Los pocos `innerHTML` usan textos fijos o escapados.
- Los archivos subidos tienen lista de tipos permitidos y tope de 50 MB. Los PDF se abren desde memoria y los archivos se sirven solo con sesión.
- El instalador verifica con **SHA-256** el Python y el clawPDF que descarga.
- El vigilante corre como SYSTEM desde `C:\Program Files\Printable`, que los usuarios no pueden modificar, y no carga código desde `ProgramData`.

## Orden sugerido

1. **#1 y #2** (Altas): son cambios chicos y cierran los dos huecos más fáciles de aprovechar.
2. **#4, #5 y #6**: cambios chicos.
3. **#3**: decidir si vale la pena mover el servidor a SYSTEM.
4. **#7 y #8**: cuando haya tiempo.

## Segunda revisión (24 de diciembre de 2026) — arreglado

| # | Hallazgo | Arreglo |
|---|---|---|
| 9 | Al instalar una actualización, los permisos de la carpeta de datos se aplicaban también a la carpeta de las claves. | El instalador ya no la toca, y tanto él como el vigilante le rehacen los permisos desde cero (`config/protegido.py`). La prueba de instalación lo comprueba en Windows, con la carpeta abierta a propósito. |
| 10 | `/media/` abría sin sesión: marcar `serve` como pública para los estáticos la marcaba para las dos rutas. | Dos vistas separadas. Una prueba recorre todas las rutas y falla si aparece una nueva sin sesión. |
| 11 | `/admin/` no tenía el freno de 5 intentos. | Usa la misma entrada que el resto. |
| 12 | La limpieza de archivos viejos corría con permisos de sistema y borraba la ruta que dijera la base. | Corre con el usuario de Windows y solo borra dentro de las carpetas de Printable. |
| 13 | Los sondeos automáticos nuevos alargaban la sesión del dueño. | Están en la lista de `config/sesion.py`; una prueba obliga a añadir los que vengan. |
| 14 | Datos de una carta real en las pruebas. | Cambiados por datos inventados. |
| 7 | Librerías sin versión fija. | `requirements-windows.lock` con versión y huella. Para actualizarlas: `uv pip compile requirements-windows.txt --python-platform windows --python-version 3.12 --generate-hashes --upgrade -o requirements-windows.lock` (y lo mismo con `-dev`). |

En GitHub, lo que instala y prueba el programa solo puede leer; publicar es un trabajo aparte, y las acciones van fijadas por su código exacto.

**Sigue pendiente el #3** (la base de datos la puede modificar cualquier usuario de Windows).
