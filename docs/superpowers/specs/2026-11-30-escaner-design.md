# Escanear desde Printable y aviso de escaneos por fuera — diseño corto

**Intención (Luis):** hoy los escaneos (Epson Scan 2) no pasan por Printable y no se cobran ni registran. El escáner puede cambiar (otra Epson u otra marca).

**Aprobado**
1. **Pantalla «Escanear».** Usa WIA de Windows, así que sirve con cualquier escáner instalado y se elige en una lista si hay varios.
   - Opciones: B/N o color; documento (200 ppp) o foto (300 ppp).
   - Se pueden juntar varias páginas en un PDF; con una sola página también se puede guardar en JPG.
   - Vista previa de cada página.
   - «Cobrar» crea una venta de Papelería con el artículo «Escaneo» × páginas, que pasa a «Hoy en caja», y guarda el archivo en la carpeta «Escaneos» (`<datos>/escaneos/AAAA-MM-DD/`), con botones «Abrir carpeta» y «Descargar».
2. **Aviso de escaneos por fuera.** El vigilante (SYSTEM) detecta la apertura de programas de escaneo conocidos (EpsonScan2.exe, escndv.exe, WFS.exe, HPScan.exe, NAPS2.exe) y la registra como alerta («Escaneo fuera del sistema»: hora, programa, usuario de Windows).
   - La lista se puede ampliar con `<datos>/programas_escaneo.txt`, un .exe por línea.
   - No bloquea esos programas; no sabe cuántas páginas se escanearon.

**Decisiones mías**
- Los empleados pueden escanear y cobrar.
- Si el artículo «Escaneo» no existe o está inactivo, no se cobra y se avisa con un enlace a Papelería.
- El backend se elige con `ESCANER_BACKEND` (`wia` en Windows, `falso` en pruebas), igual que las impresoras.
- Cada apertura de un programa se anota una vez, no cada vez que se revisa.
