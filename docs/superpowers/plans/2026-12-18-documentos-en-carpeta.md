# Documentos en carpeta — plan

1. App `documentos`: `carpeta.py` (raíz, código, nombre de carpeta válido en Windows, JSON atómico, colección con
   buscar/leer/escribir/listar), `ConfigDocumentos` (ruta), página Documentos y cambio de carpeta (dueño).
2. Currículums: `curriculos/almacen.py` (clase Curriculum en archivos, foto, audios.json con candado), cobros y
   huellas con `curriculum_codigo`, Trabajo con `curriculum_codigo`, vistas/plantillas/retención/cola de audios.
3. Cartas: `cartas/almacen.py` (Carta, empresas.json), cobros y huellas con `carta_codigo` y `documento`.
4. Migraciones: agregar códigos y copiar, exportar a la carpeta, quitar FK y modelos.
5. Pruebas adaptadas + capturas + migración probada con la base de demo.
