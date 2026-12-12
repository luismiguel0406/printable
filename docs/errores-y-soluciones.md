# Errores encontrados y cómo se resolvieron

Registro de los problemas que aparecieron al construir y probar Printable, con su causa y su solución. Más reciente primero dentro de cada sección.

## Impresión y Ctrl+P

| Problema | Causa | Solución |
|---|---|---|
| Lo enviado con Ctrl+P a «Printable» no llegaba a la bandeja; solo funcionaba arrastrar el archivo. | clawPDF descarta toda su configuración y vuelve a la de fábrica, con el autoguardado apagado, si falta `ApplicationProperties\ApplicationVersion` o es menor que 90. Printable no escribía esa clave. | `instalador/clawpdf.py` escribe `ApplicationVersion=90` y `SettingsVersion=5`, la ruta escapada como la guarda clawPDF (`\\`) y un perfil propio («PrintableGuid») mapeado a la impresora «Printable». La prueba de CI ya confirma que el trabajo llega. |
| Al arrastrar un documento o usar Ctrl+P se abría la ventana de clawPDF. | La misma de arriba: con la configuración de fábrica clawPDF pregunta dónde guardar. | Igual que arriba. |
| Printable modificaba el perfil predeterminado de clawPDF, que podía usar otra impresora clawPDF (por ejemplo, la de CyberPlanet). | Se escribía siempre en `ConversionProfiles\0`. | El perfil y el mapeo de Printable se agregan al final de las listas de clawPDF, o se reutilizan si ya existen, sin tocar lo demás. |
| Con Printable instalado, CyberPlanet no podía imprimir. | El vigilante cancela todo lo que llega directo a una impresora real sin el prefijo `Printable#<id>`, y el instalador deja «Printable» como predeterminada. | Es intencional: los dos sistemas no pueden controlar las impresoras a la vez. Para volver a CyberPlanet hay que cerrar o desinstalar Printable y poner la Epson como predeterminada. |
| `win32print has no attribute GetPrinterDriver`. | Esa función no existe en pywin32. | Se usa `EnumPrinterDrivers` (nivel 6, con respaldo al 2) y la versión del driver que trae el DEVMODE. |
| Un PDF dañado quedaba bloqueado en Windows y no se podía borrar. | PyMuPDF dejaba el archivo abierto. | Los PDF se abren desde memoria: `pymupdf.open(stream=bytes)`. |
| El botón Imprimir se deshabilitaba solo. | La actualización periódica de la bandeja (htmx) disparaba el evento que deshabilita el botón. | Solo se deshabilita cuando la petición viene del formulario `#opciones`. |

## Instalación, desinstalación y Windows

| Problema | Causa | Solución |
|---|---|---|
| Después de desinstalar Printable, CyberPlanet no imprimía. | El desinstalador dejaba la impresora «Printable» como predeterminada. Además se había detenido el servicio **PrintCtrl**, que es de CyberPlanet. | Al desinstalar (`configurar.py quitar`) se quita la impresora «Printable» y el vigilante, y vuelve la predeterminada anterior. PrintCtrl se vuelve a iniciar en `services.msc` o reiniciando la PC. |
| La predeterminada «anterior» que se recordaba era «clawPDF». | El MSI de clawPDF puede ponerse como predeterminado antes de que se guarde la anterior. | Se guarda en el paso `datos`, antes de instalar clawPDF, y solo si es una impresora real. Al restaurar, si la guardada ya no existe, se usa la primera impresora real. |
| Un empleado podía cerrar Printable desde el Administrador de tareas e imprimir sin pagar. | Todo corría como un programa normal en la sesión del usuario. | El vigilante de colas corre como **SYSTEM** (tarea programada «Printable\Vigilante», que se relanza cada 5 min). Con una cuenta estándar de Windows no se puede detener. Lo que se imprima por fuera queda registrado (ver Auditoría). |
| Se pensó en registrar el vigilante como servicio de Windows. | `pythonservice.exe` da problemas con el Python embebido. | Tarea programada como SYSTEM: el mismo efecto con menos piezas. |
| Dos procesos escribían el mismo archivo de log. | La app y el vigilante usaban `printable.log`, y la rotación falla en Windows. | El vigilante escribe en `vigilante.log` (variable `PRINTABLE_LOG`). |
| La cuenta estándar no podía escribir en la base de datos. | Los archivos de `%ProgramData%\Printable` los creaba el administrador. | Paso `permisos`: `icacls … /grant *S-1-5-32-545:(OI)(CI)M /T`. |
| El Ctrl+P no quedaba configurado en otras cuentas de Windows. | La configuración de clawPDF vive en HKCU y el instalador corre como administrador. | Al iniciar sesión, cada usuario ejecuta `configurar.py clawpdf` desde el inicio común. |
| Las tarifas de la v1 quedaban huérfanas si la Epson se llamaba distinto en Windows. | La migración buscaba la impresora por un nombre fijo. | Se corrigieron las migraciones y los trabajos de la v1 se asignaron a la Epson. |
| Al iniciar sesión por primera vez, `/favicon.ico` redirigía a la pantalla de primer uso. | La ruta no estaba en las rutas libres del middleware. | Se agregó a `LIBRES` en `config/primer_uso.py`. |

## Auditoría

| Problema | Causa | Solución |
|---|---|---|
| La alerta roja no se quitaba aunque se marcara como revisada. | Contaba también los «periodos sin vigilancia», que aparecen al suspender la PC, al reiniciar o al apagar con el inicio rápido de Windows (el contador de tiempo de Windows no se reinicia). | La alerta solo cuenta **impresiones fuera del sistema** (evento 307 del registro PrintService). Los periodos se muestran en Historial solo como información. |
| Cada mañana salía «vigilante apagado» por haber apagado la PC. | El hueco se medía desde el último latido. | Se descuenta el tiempo antes del arranque de Windows. Quedó en segundo plano con el cambio anterior. |

## Precios

| Problema | Causa | Solución |
|---|---|---|
| Una hoja llena de color salía casi al mismo precio que una casi vacía, y muy por debajo del mercado. | El precio salía del **costo** de tinta y papel más un margen, y la tinta de la L355 es muy barata. | Precios por **tramos de % de color** en cada perfil (Negro y Color), como CyberPlanet. El costo queda como «costo aprox.», visible solo para el dueño. |
| El aviso de «tarifas en 0» ya no aplicaba. | Ahora el precio sale de los tramos. | El aviso revisa si todos los tramos del perfil están en 0 y enlaza al perfil. |

## Interfaz

| Problema | Causa | Solución |
|---|---|---|
| «GAME OVER» se montaba encima de la barra de vida. | Era una capa sobre toda la tarjeta. | El propio contador cambia a «GAME OVER», con la caída y el glitch, y la barra se oculta. |
| La animación de «GAME OVER» se repetía cada 15 s. | htmx refresca las tarjetas y se reiniciaba la animación. | Se recuerda qué alquiler ya «cayó» y después solo queda el glitch. |
| «papelogrago…» salía al final de Papelería. | El orden distinguía mayúsculas de minúsculas. | Se ordena por `Lower("nombre")`. |

## Pruebas y CI (GitHub Actions)

| Problema | Causa | Solución |
|---|---|---|
| La prueba de instalación siempre fallaba en el paso del Ctrl+P. | El mismo error de clawPDF de arriba, no una limitación del servidor de GitHub como se creía. | Corregido. Además, ese paso ya no detiene la prueba si falla, para que siempre se comprueben la reinstalación y la desinstalación. |
| La prueba terminaba con código 1 aunque todo pasara. | El último `schtasks /Query` (tarea ya borrada) dejaba código 1. | `exit 0` al final de `probar_instalacion.ps1`. |
| Error 1603 al instalar clawPDF en una corrida. | Fallo intermitente de Windows Installer en el servidor de GitHub. | Al repetir la corrida pasó; no requiere cambios. |
| La espera en PowerShell daba «verdadero» siempre. | La salida del script se tomaba como valor de la condición. | `| Out-Host` y comparar con `-eq $true`. |
| La prueba de «reinstalar conserva los datos» nunca llegaba a correr. | Dependía de que el Ctrl+P funcionara. | Comprueba un dato propio (el usuario `ci`) con `prueba_humo.py datos`. |
| Pruebas rotas al cambiar los papeles (Oficio → Legal, Mate/Cartulina). | Los nombres estaban fijos en las pruebas. | Se actualizaron las pruebas. |
| Pruebas de primer uso fallaban. | El cliente de pruebas entraba con sesión iniciada. | Esas pruebas usan `cliente_anonimo`. |
| La prueba de «agregar artículo» chocaba con los productos iniciales. | Ya existía un «Folder». | Se usa otro nombre en la prueba. |
| Las rutas de Windows salían mal en las pruebas en Linux. | `Path` usa `/` en Linux. | `PureWindowsPath` en el XML de la tarea. |

## Impresiones de Printable marcadas como «fuera del sistema»

**Síntoma:** con Printable abierto, la auditoría marcaba como impresas fuera del sistema trabajos que sí se mandaron desde Printable.

**Causa:** tras una actualización de seguridad, Windows ya no anota el nombre del documento en el registro de impresiones (evento 307): pone «Print Document» salvo que la política «Allow job name in event logs» esté activa. La auditoría reconocía los trabajos de Printable por el nombre «Printable#<id> …», así que ninguno coincidía.

**Solución:**
- La auditoría reconoce los trabajos de Printable por **número de trabajo + impresora + hora** (enviado en las últimas 2 horas), aunque el nombre esté oculto. Si el nombre sí aparece, además tiene que ser ese mismo trabajo.
- El instalador activa la política (`HKLM\SOFTWARE\Policies\Microsoft\Windows NT\Printers\ShowJobTitleInEventLogs = 1`) para que las impresiones de afuera muestren su nombre en «Revisar». Toma efecto al reiniciar la PC.
- Las marcas que ya estaban hechas no se borran solas: se marcan como revisadas.
