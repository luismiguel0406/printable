# Monedas de juegos — diseño corto

## Por qué
Luis vende recargas de juegos: diamantes de Free Fire (los recarga en PagoStore con el ID del jugador) y Robux
(entra a la cuenta del cliente en el navegador y paga con su PayPal). Hoy no quedan en el diario de ventas ni se
sabe la ganancia. A veces PagoStore le da un descuento de vendedor: ese día el costo baja y la ganancia es suya.

## Objetivo
Anotar cada recarga en Printable en segundos, con el costo habitual del paquete (fijo), y que entre al cuadre, al correo y al
gráfico como «Monedas de juegos».

## No objetivos / anti-objetivos
- No leer PagoStore ni PayPal (iframe imposible; PagoStore sin API; PayPal tarda hasta 3 h). Conciliar con
  PayPal queda para después.
- Nunca guardar contraseñas de cuentas de clientes: no hay campo para eso.
- Sin inventario de Robux (opción 3 descartada: Luis compra en la cuenta del cliente).

## Enfoques considerados
1. **Registro manual con costo variable (elegido).** Pantalla «Monedas»: juego → paquete → ID/usuario → costo
   del día (viene el habitual) → Registrar. Simple, funciona igual para las dos plataformas.
2. Iframe que lea la recarga: imposible por seguridad del navegador.
3. Importar desde la API de PayPal: retraso de horas, requiere app de desarrollador; queda como extra futuro.

## Diseño
- App `monedas`.
  - `Paquete`: juego (freefire | roblox), nombre («310 diamantes»), precio, costo habitual, activo, orden.
    Nombre único por juego (sin mayúsculas). Solo el dueño crea/edita/oculta paquetes (precio = regla de Luis).
  - `VentaMoneda`: fecha, usuario, paquete (SET_NULL), juego, nombre y precio copiados, `jugador` (ID de Free
    Fire o usuario de Roblox, obligatorio, ≤60), `referencia` opcional (nº de transacción PayPal, ≤60), `costo`,
    `anulada`. `ganancia = total - costo`.
- Pantalla `/monedas/`: pestañas Free Fire / Roblox, botones de paquete, campo ID/usuario (etiqueta cambia),
  «Cobro» y «Costo» fijos del paquete (nadie los cambia al vender: Luis pidió que el operador no pueda
  declarar el costo; los descuentos los revisa él aparte), ganancia en vivo, referencia opcional, «Registrar venta». Debajo: «Ventas de hoy» con total y ganancia,
  y un buscador por ID/usuario que muestra sus últimas 50 recargas de cualquier fecha.
- Anular: solo el dueño, igual que Papelería.
- `/monedas/paquetes/`: solo el dueño; agregar, editar precio/costo/nombre, ocultar/mostrar.
- Menú lateral: «Monedas» después de Papelería.
- Integración: `Resumen.monedas` (Hoy en caja, Ventas por día), categoría «Monedas de juegos» en el cuadre por
  correo y en el gráfico; el correo agrega «Ganancia en monedas» cuando hubo ventas; las anuladas cuentan en
  «venta(s) anulada(s)».
- Sin paquetes cargados de fábrica (Luis pone sus precios); la pantalla invita al dueño a agregarlos.

## Queda al constructor
Estilos siguiendo las pantallas existentes; mensajes y validaciones en el tono de Papelería.
