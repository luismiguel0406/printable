# Fidelización de consolas (Club 5+1 y Plan Black)

## Para qué
Hoy los clientes de consolas tienen tarjetas de papel: **Club 5+1** (blanca, para captar nuevos: 5 horas + 1 gratis) y **Plan Black** (negra, para frecuentes: 4 horas + 1 gratis). El sistema cuenta las horas pagadas para que no se sellen horas que no se cobraron, no se pierdan si el cliente pierde la tarjeta y los frecuentes suban de plan solos.

## Decidido con Luis
- Todo cliente nuevo empieza en Club 5+1.
- Sube **automáticamente** a Plan Black al completar **2 tarjetas de Club 5+1 en los últimos 60 días**. Printable avisa para entregarle la tarjeta negra.

## Cómo funciona (propuesta de Claude, a corregir)
- **Cliente:** nombre y teléfono (el teléfono no se repite). Lo registra cualquier empleado al iniciar una consola. Ponerlo es opcional.
- **Al iniciar una consola:** se busca al cliente por teléfono o nombre y se ve su tarjeta (casillas llenas, plan). Si tiene hora gratis, aparece «Usar hora gratis».
- **Sumar horas:** al terminar o vencer el alquiler, se suman los **minutos cobrados** (los mismos que van a caja, en bloques de 30 min). Dos de 30 min = 1 casilla. Las horas gratis no suman.
- **Tarjeta completa:** al llegar a 5 h (Club) o 4 h (Black) queda 1 hora gratis disponible; lo que sobre pasa a la tarjeta siguiente. Se pueden acumular varias horas gratis.
- **Hora gratis:** alquiler de 60 min a RD$ 0, marcado como premio, visible en «Hoy en caja» y en ventas por día sin sumar dinero.
- **Subir de plan:** se revisa al completar cada tarjeta. Al subir, las horas de la tarjeta en curso se conservan (3 de 5 pasa a 3 de 4). **No baja** nunca de Black (decisión de Claude: más simple y no castiga al cliente).
- **Pantalla Clientes:** lista con buscador, plan, progreso y horas gratis. El dueño ve el historial y puede corregir el plan o el saldo a mano.
- **Olvidaron poner el cliente:** en la tarjeta de la consola hay «Asignar cliente» mientras juega; los alquileres terminados hoy sin cliente aparecen debajo de las consolas para asignarlos hasta el cierre del día (aprobado por Luis). Al asignar uno terminado se le suman sus horas en ese momento.
- **Aviso de subida:** mensaje en Consolas: «Ana Pérez subió a Plan Black: entrégale la tarjeta negra».
- La tarjeta de papel sigue igual; lo que vale es lo del sistema.

## Fuera de alcance
Mensajes por WhatsApp, puntos por impresiones o papelería, imprimir las tarjetas desde Printable, cambiar las reglas desde la pantalla (las cifras 5, 4, 2 tarjetas y 60 días quedan fijas en el código por ahora).

## Opciones que se consideraron
1. **Contar horas en el sistema (elegida):** evita sellos falsos y no depende de la tarjeta de papel.
2. Solo registrar sellos a mano en el sistema: igual de fácil de falsear que el papel.
3. Tarjeta con código QR escaneado: más trabajo y hace falta un lector; no aporta mucho más que el teléfono.
