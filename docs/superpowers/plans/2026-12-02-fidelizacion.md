# Fidelización de consolas — plan

> Ejecución: superpowers:executing-plans (inline). Spec: docs/superpowers/specs/2026-12-02-fidelizacion-design.md

**Goal:** contar las horas pagadas de consola por cliente, dar horas gratis (Club 5+1 / Plan Black) y subir a Black automáticamente.
**Architecture:** todo dentro de la app `consolas`: modelos `Cliente` y `TarjetaCompletada`, campos nuevos en `Alquiler`, reglas en `consolas/fidelidad.py`, vistas y plantillas en la misma app.
**Tech Stack:** Django 5.2, htmx, pytest.

## Global Constraints
- Club 5+1: meta 300 min; Plan Black: meta 240 min. Sube a Black con 2 tarjetas de Club completadas en los últimos 60 días. Nunca baja.
- Solo cuentan minutos **cobrados**; la hora gratis (60 min, premio) no suma.
- El teléfono se guarda solo con dígitos y no se repite.
- Cualquier empleado registra y asigna clientes; corregir plan/saldo es solo del dueño.
- Asignar después: alquiler activo, o terminado hoy (fecha local) sin cliente.

## Review Focus
- Premio terminado en los primeros 2 min: se devuelve la hora gratis.
- Premio extendido: solo se cobra lo que pasa de 60 min y solo eso suma.
- Cancelar (dueño) un alquiler ya acreditado: se descuentan esas horas.
- Asignar un cliente dos veces o a un alquiler de ayer: se rechaza.
- El refresco cada 15 s no borra lo que el empleado está escribiendo.

### Task 1: Reglas y modelos (`consolas/models.py`, `consolas/fidelidad.py`, `consolas/servicios.py`, tests/consolas/test_fidelidad.py)
- `Cliente(nombre, telefono unique, plan club|black, minutos, gratis, aviso_black bool, creado)`; `TarjetaCompletada(cliente, plan, fecha)`; `Alquiler.cliente FK null`, `premio bool`, `acreditado int`.
- `fidelidad.meta(plan)`, `acreditar(cliente, minutos, ahora) -> int tarjetas completadas`, `descontar(cliente, minutos)`, `normalizar_telefono(txt)`, `buscar_o_crear(telefono, nombre)`.
- `servicios.minutos_pagados(alquiler)`; `iniciar(..., cliente=None, premio=False)`; precio con minutos pagados en iniciar/extender/restar/terminar; `terminar` acredita (o devuelve la hora gratis); cancelar descuenta; `asignar(alquiler, cliente)`.

### Task 2: Pantallas (`consolas/views.py`, `urls.py`, plantillas, `static/js/consolas.js`, `templates/base.html`)
- Tarjeta libre: campo teléfono + ficha htmx (`consolas:ficha`) con nombre nuevo o progreso y «Usar hora gratis».
- Tarjeta ocupada: nombre y progreso, o «Asignar cliente».
- Debajo: «Terminados hoy sin cliente» con asignar. Arriba: avisos de subida a Black con «Entregada».
- `consolas:clientes` (lista + buscador) y `consolas:cliente_editar` (solo dueño). Menú «Clientes».
- Mensaje al terminar con el progreso; evento «tarjeta completa» con aviso «1 HORA GRATIS».
- El refresco automático se pausa mientras hay algo escrito o abierto.

### Task 3: Revisión y capturas del flujo al terminar
