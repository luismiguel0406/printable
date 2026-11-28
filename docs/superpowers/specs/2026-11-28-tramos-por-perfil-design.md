# Precios por % de color en cada perfil — diseño corto

**Intención (Luis):** cobrar como CyberPlanet: «hasta X % de color → precio». El perfil decide qué tabla se usa, porque «50 % en glossy alta calidad» no vale lo mismo que «50 % en Bond normal».

**Decisiones de Luis**
- Las tablas viven en **cada perfil**. Un perfil de color tiene dos tablas: Negro (páginas sin color) y Color. Un perfil B/N tiene solo Negro.
- Sin botón de «copiar a otra impresora».
- Solo el dueño edita las tablas.

**Enfoques considerados:** tablas por impresora como CyberPlanet (descartado: el papel debe cambiar el precio); grupos de precios compartidos entre perfiles (más trabajo, no hace falta hoy); **tablas en el perfil (elegido)**.

**Comportamiento**
- Cada página: % de la hoja con tinta (píxeles no blancos, sin intensidad, como CyberPlanet). Si el perfil es de color y la página tiene color, se usa la tabla Color; si no, la Negro. Se toma el primer tramo cuyo «hasta %» sea ≥ al % de la página, redondeado hacia arriba; si ninguno alcanza, el último.
- Al lado de cada página se ve: «Medio color · 43 % — RD$ 45».
- Perfil sin tramos en la tabla que necesita: error claro con enlace a editar el perfil.
- Valores de arranque para todos los perfiles, los existentes y los nuevos (los de CyberPlanet de Luis):
  - Negro: Texto B/N 21 → 20 · Texto/Foto 50 → 25 · Foto grande B/N 75 → 35 · Pleno B/N 100 → 40.
  - Color: Varias imágenes 25 → 35 · Medio color 50 → 45 · Semi completo 80 → 60 · Completo 100 → 70.
- Duplicar un perfil copia sus tramos.
- La fórmula de costos ya no pone el precio. Queda como «costo aprox.» visible solo para el dueño (mi decisión, avisada a Luis).
- Copias no cambia.
