# PayPal fase 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans.

**Goal:** Conectar Printable con PayPal Transaction Search y mostrar una lista de prueba de cargos.
**Architecture:** App `paypal` (modelos, cliente HTTP inyectable, tarea del vigilante, pantalla del dueño); el Secret usa el mecanismo de `cuadre.secreto` generalizado por nombre.
**Tech Stack:** Django 5.2, urllib (sin dependencias nuevas), pytest.
**Spec:** docs/superpowers/specs/2026-12-15-paypal-conciliacion-design.md

## Global Constraints
- Secret nunca en BD ni en HTML; solo el vigilante lo lee. Pantalla solo dueño.
- API Live `https://api-m.paypal.com`; rango ≤ 31 días; `fields=all`; `page_size=500`.

## Review Focus
- Transacción repetida en dos sincronizaciones → una sola fila.
- Error 401/403/red → mensaje claro, sin excepción en el vigilante.
- Varias páginas de resultados → se recorren todas.
- Cargo entrante (monto positivo) con «Roblox» en el texto → no se clasifica.
- Plataforma asignada a mano → la reclasificación automática no la pisa.

### Task 1: Secreto por nombre
`cuadre/secreto.py`: `guardar_pendiente(clave, nombre="correo")`, `absorber_pendiente(proteger=..., nombre="correo") -> bool`, `leer(nombre="correo")`. Tests: `test_secreto_por_nombre_no_se_mezcla`.

### Task 2: Modelos, cliente y sincronización
`paypal/models.py` (`ConfigPayPal.cargar()`, `TransaccionPayPal`), `paypal/cliente.py` (`ErrorPayPal`, `transacciones(client_id, secret, desde, hasta, http=None) -> list[dict]`), `paypal/sincronizar.py` (`normalizar(detalle) -> dict`, `clasificar(tx, cfg) -> str`, `guardar(detalles, cfg) -> int`, `tick(ahora=None)`).
Tests: paginación, 401, 403, red, normalizar, clasificar (saliente/entrante, sin mayúsculas), guardar idempotente, manual no se pisa, tick prueba y diaria.

### Task 3: Pantalla
`/paypal/` solo dueño: form (client_id, secret password vacío, textos), «Probar conexión», lista de los últimos 100 cargos con detalle crudo, asignar plataforma. Enlace desde «Cuadre por correo» y Ventas por día. Vigilante llama `paypal.sincronizar.tick()`.
Tests: empleado 403, guardar deja pendiente sin tocar BD, secret nunca en HTML, prueba marca pedida, lista muestra montos, asignar a mano.
