# Conciliación con PayPal — diseño

## Por qué
Las recargas (Monedas) se registran con un costo fijo por paquete. PagoStore a veces le da a Luis un descuento de
vendedor; además, una recarga hecha en PayPal y no anotada en Printable sería dinero perdido. Comparando lo que
debió costar (Printable) con lo que PayPal cobró, Luis ve el descuento real y detecta recargas sin anotar.

## Datos de Luis
Cuenta PayPal Business. PagoStore cobra en pesos (DOP); Roblox en dólares (USD).

## Objetivos
1. Conectar Printable con la API Transaction Search de PayPal (app REST propia, Live).
2. Conciliación diaria por plataforma: esperado (costos registrados) vs pagado (PayPal) y diferencia.
3. Mostrarla en el Historial (solo dueño) y en el correo del cuadre (día anterior, por el retraso de PayPal).

## No objetivos / anti-objetivos
- No guardar el Secret de PayPal en la base de datos ni mostrarlo en pantalla.
- No mezclar otros gastos de PayPal: solo cuentan los cargos reconocidos como PagoStore o Roblox.
- No convertir monedas: Roblox se concilia en US$ (costo en US$ por paquete), PagoStore en RD$.

## Enfoques considerados
1. Total de PayPal escrito a mano — simple, depende de la memoria. Descartado como principal.
2. Importar CSV de actividad — sin credenciales, pero con un paso manual diario.
3. **API Transaction Search (elegido)** — automático; requiere cuenta Business (la tiene) y una app con
   Transaction Search activado.

## Diseño
### Fase 1 (esta entrega): conexión y lista de prueba
- App `paypal`. `ConfigPayPal` (singleton): client_id, `secret_guardado`, un solo campo de «chips» con los
  nombres que identifican las recargas en PayPal (por defecto pagostore, roblox; pedido de Luis), prueba
  pedida/resultado, última sincronización/error. La plataforma de cada cargo es el chip que lo reconoció.
- El Secret sigue el camino de la clave de Gmail: la pantalla lo deja en un archivo pendiente y el vigilante
  (SYSTEM) lo mueve a la carpeta protegida; solo el vigilante habla con PayPal.
- «Probar conexión»: el vigilante pide token, trae los últimos 7 días y los guarda; la pantalla muestra el
  resultado y la lista (fecha, comercio/descripción, monto y moneda, código de evento, plataforma reconocida),
  con el detalle crudo desplegable para ajustar el filtro con datos reales.
- Cada mañana (desde las 06:00) el vigilante trae los últimos 3 días; las transacciones se guardan por su
  número único (nunca dobles).
- Solo cuentan cargos salientes (monto negativo) cuyo comercio, nombre, asunto o artículos contengan un chip
  (sin mayúsculas). El dueño puede asignar o quitar el chip a mano. En la fase 2 se indica qué chip es Free
  Fire y cuál Roblox.
- Errores claros: credenciales malas, permiso Transaction Search faltante (puede tardar hasta 9 h), sin red.

### Fase 2 (después de ver datos reales)
- `Paquete.costo_usd` para Roblox. Conciliación por día y plataforma en el Historial y en el correo; alerta
  cuando lo pagado supera lo esperado (recarga sin anotar o costo desactualizado).
