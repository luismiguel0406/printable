# Tramos por perfil — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans.

**Goal:** precio por página = tramo «hasta % de color» de la tabla del perfil.
**Spec:** `docs/superpowers/specs/2026-11-28-tramos-por-perfil-design.md`

## Review Focus
1. Página 0 % (en blanco): primer tramo de la tabla.
2. Página en color con perfil B/N: tabla Negro.
3. Perfil de color con página sin color: tabla Negro.
4. Perfil sin tramos en la tabla necesaria: error, no RD$ 0.
5. Duplicar copia tramos, no crea duplicados.

### Task 1: Modelo `TramoPrecio` y valores de arranque
- `perfiles.TramoPrecio(perfil FK related_name="tramos", tipo in {"negro","color"}, nombre, hasta 1..100, precio)`, único `(perfil, tipo, hasta)`, ordenado por tipo y hasta.
- `perfiles.tramos.TRAMOS_INICIALES` y `crear_iniciales(perfil)`: señal post_save al crear un perfil, más una migración de datos para los perfiles existentes.
- `duplicar` copia los tramos.
- `tramo_para(perfil, porcentaje: float, con_color: bool) -> TramoPrecio`, que lanza `KeyError` con mensaje si la tabla está vacía.
- Tests: valores de arranque, búsqueda (0 %, 21 %, 21.2 % → 50, 150 % → último), B/N usa Negro, tabla vacía ⇒ KeyError, duplicar.

### Task 2: Medición y estimación
- `trabajos.cobertura.porcentaje_con_tinta(img) -> float` (píxeles con min(R,G,B) < 245, ×100, 1 decimal).
- `estimar` usa `es_color` + `porcentaje_con_tinta` + `tramo_para`. `DetallePagina` suma `tramo`, `porcentaje` y `con_color`. `precio.precio` es el del tramo y el costo de la fórmula queda en `precio.costo` (None si no hay costo de hoja).
- `tarifas_en_cero` ⇒ «todos los tramos del perfil en 0».
- Plantilla `_estimacion.html`: columnas Pág. / Tramo / Precio y «Costo aprox.» solo para el dueño. La figcaption muestra el tramo.
- Tests: página blanca, media y llena con precios esperados; página en color con perfil B/N; costo aprox. visible solo para el superusuario.
- Ajustar los tests existentes que asumían precios de la fórmula.

### Task 3: Editar tramos en el perfil
- La vista `perfiles:tramos` (POST, solo_dueno) guarda dos formsets (prefijos `negro` y `color`; Color solo si el perfil es de color) con nombre, hasta, precio y borrar, más 2 filas vacías.
- Va en `perfiles/form.html` como sección «Precios por % de color».
- Valida «hasta» de 1 a 100, sin repetir dentro de la tabla, y precio ≥ 0.
- Tests: el dueño guarda y borra, el empleado recibe 403, un «hasta» repetido da error.
