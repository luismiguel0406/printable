# Cartas — diseño

Aprobado por Luis («Todo lo que dijiste», 2026-12-18). Ejemplo de referencia: su «Carta de trabajo – Rafael Rey
Lantigua Jorge» (Arial 12, interlineado 1.5, márgenes 1", datos en negrita, carta 8.5×11).

## Por qué
En el negocio se hacen cartas a pedido (de trabajo y otras). Hoy se escriben a mano en Word cada vez, sin cobro
controlado. Se quiere: rápido de llenar, con el texto legal bien escrito (montos y fechas en letras), cobrado antes de
imprimir y contado en caja y cuadre, igual que los currículums.

## Qué hace
- Menú «Cartas»: lista con búsqueda (persona o empresa), estado del cobro, «Nueva carta».
- Seis tipos: trabajo, recomendación, renuncia, no objeción, poder (simple), solicitud de vacaciones. Cada tipo tiene
  sus campos y su texto. Elegir el tipo cambia el formulario.
- Formulario + vista previa en vivo al lado (HTML carta 8.5×11, igual al PDF).
- Lo calcula Printable: monto en letras («cincuenta mil pesos dominicanos con 00/100»), fecha en letras
  («a los dieciocho (18) días del mes de diciembre del año dos mil veintiséis (2026)»), el señor/la señora y
  portador/portadora según género, cédula con formato 000-0000000-0, «enero de 2022» desde un mes/año.
- Empresas recordadas: al escribir la empresa se autocompletan firmante, su cargo y la ciudad con lo último usado.
- Plantillas: la de fábrica (estilo de Luis) para cada tipo. El dueño puede subir plantillas Word propias por tipo
  (docxtpl, mismas variables y textos calculados). Vista previa de plantilla Word = imagen de la primera hoja.
- Salidas: «Enviar a Imprimir» (PDF sellado) y «Descargar Word» (el de fábrica se arma con python-docx en el mismo
  estilo; el del dueño se llena con docxtpl). Ambas exigen cobro.
- Cobro: un precio por carta (Cartas → Precio, solo dueño). Reimprimir la misma carta sin cambios no se vuelve a
  cobrar; cambios del mismo día van incluidos; cambios otro día = nuevo cobro. El dueño puede anular cobros.
- Caja y cuadre: categoría «Cartas» en Hoy en caja, Ventas por día, gráfico, Historial y correo del cuadre.
- Sello: el PDF lleva una referencia opaca (mismo formato que currículums, firma distinta). No hay detector de
  «parece carta» en Imprimir (se puede agregar luego).

## No hace (por ahora)
Detector de cartas en Imprimir, firma digital, membrete con logo, notarización del poder.

## Enfoque
Texto de cada carta generado en Python como bloques (párrafos con alineación y negritas) → un renderizador HTML
(vista y PDF por Edge/Chrome, ya existe) y uno Word (python-docx). Plantillas del dueño con docxtpl reutilizando
`curriculos.word`. Descartado: plantillas de fábrica en Word con vista previa por conversión (lento en cada tecla).

## Anexo (2026-12-18): los documentos se guardan en una carpeta de la PC, no en la base de datos

Aprobado por Luis. Raíz por defecto `Documentos públicos\Printable` (`%PUBLIC%\Documents\Printable`; fuera de
Windows `DATOS_DIR/documentos`), cambiable por el dueño. Dentro: `Currículums\<Nombre> (<CÓDIGO>)\` y
`Cartas\<Tipo> - <Persona> (<CÓDIGO>)\`, cada una con `datos.json`, y en currículums `foto.jpg` y `audios\` +
`audios.json`; además el último Word/PDF generado. Empresas para autocompletar: `Cartas\empresas.json`.
En la base de datos quedan solo cobros (con el código del documento y un texto para Historial/cuadre), huellas de
texto y precios/plantillas. Código: 6 caracteres A-Z2-9; los documentos que ya existían conservan su número como
código, así sus sellos viejos siguen valiendo. Una migración pasa a la carpeta lo que ya existe y lo borra de la
base de datos.
