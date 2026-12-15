# Monedas de juegos Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Registrar recargas de Free Fire y Roblox con su costo del día y sumarlas al cuadre.
**Architecture:** Nueva app Django `monedas` (modelos, vistas, plantillas) + campo `monedas` en `trabajos.resumen.Resumen`, que alimenta Hoy en caja, Ventas por día, el correo y el gráfico.
**Tech Stack:** Django 5.2, SQLite, pytest-django.
**Spec:** docs/superpowers/specs/2026-12-14-monedas-juegos-design.md

## Global Constraints
- Solo el superusuario crea/edita paquetes (precio) y anula ventas (`config.permisos.solo_dueno`).
- Ningún campo de contraseña en modelos ni formularios.
- Categoría visible: «Monedas de juegos»; menú: «Monedas».
- `jugador` obligatorio, ≤60; `referencia` opcional, ≤60; costo 0..999999.99.

## Review Focus
- Paquete inactivo o de otro juego enviado por POST → rechazado, no se registra.
- Empleado manda `precio` en el POST → se ignora; total = precio del paquete.
- Costo vacío/negativo/texto → error, nada se guarda.
- Venta anulada → no suma en Hoy en caja, por día, correo ni gráfico.
- Buscar jugador con texto con `<script>` → se muestra escapado (autoescape).

---

### Task 1: Modelos y admin
**Files:** Create `monedas/{__init__,apps,models,admin}.py`, migración `0001`; Modify `config/settings.py`; Test `tests/monedas/test_monedas.py`
**Produces:** `Paquete(juego, nombre, precio, costo, activo, orden)`, `JUEGOS = [("freefire","Free Fire"),("roblox","Roblox")]`; `VentaMoneda(fecha, usuario, paquete, juego, nombre, total, costo, jugador, referencia, anulada)`, `VentaMoneda.ganancia -> Decimal`.
- [ ] test `test_ganancia_es_total_menos_costo`, `test_nombre_unico_por_juego` (IntegrityError en mismo juego, permitido en otro) → FAIL → implementar → PASS → commit.

### Task 2: Pantalla de venta, anular, buscar
**Files:** Create `monedas/{urls,views}.py`, `monedas/templates/monedas/vender.html`; Modify `config/urls.py` (`monedas/`), `templates/base.html` (enlace tras Papelería)
**Produces:** URLs `monedas:vender` (GET/POST), `monedas:anular` (POST, solo dueño). POST campos: `paquete`, `jugador`, `costo`, `referencia`. GET `q` filtra por `jugador__icontains`, últimas 50.
- [ ] tests: `test_registrar_venta_copia_precio_y_costo_del_dia`, `test_post_ignora_precio_mandado`, `test_paquete_inactivo_rechazado`, `test_jugador_obligatorio`, `test_costo_invalido`, `test_solo_dueno_anula`, `test_buscar_por_jugador_todas_las_fechas`, `test_buscar_escapa_html`, `test_menu_muestra_monedas` → FAIL → implementar → PASS → commit.

### Task 3: Paquetes (dueño)
**Files:** Modify `monedas/{urls,views}.py`; Create `monedas/templates/monedas/paquetes.html`
**Produces:** `monedas:paquetes` (GET/POST crear), `monedas:paquete_editar` (POST), `monedas:paquete_activo` (POST).
- [ ] tests: `test_empleado_no_entra_a_paquetes` (403), `test_dueno_crea_y_edita_paquete`, `test_ocultar_paquete_lo_quita_de_vender` → FAIL → implementar → PASS → commit.

### Task 4: Integración con caja, correo y gráfico
**Files:** Modify `trabajos/resumen.py` (`monedas: Decimal = Decimal("0")`, en total y ambas funciones), `trabajos/views.py` (suma), `templates/_resumen_dia.html`, `trabajos/templates/trabajos/por_dia.html`, `cuadre/correo.py` (`NOMBRES["monedas"]="Monedas de juegos"`, `ganancia_monedas` en `armar`, línea «Ganancia en monedas» en texto y html, anuladas suman), `cuadre/templates/cuadre/correo.html`
- [ ] tests: `test_resumen_del_dia_suma_monedas_sin_anuladas`, `test_resumen_por_dia_incluye_monedas`, `test_correo_tiene_monedas_y_ganancia`, `test_grafico_tiene_serie_monedas`, `test_anulada_cuenta_en_alertas` → FAIL → implementar → suite completa PASS → commit.
