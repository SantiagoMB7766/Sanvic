# Y16/v1 · cotejo interno tras dos cierres (inactivo)

Implementación de laboratorio de [DEC-M-C04-POS r1](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7823112839).
La [conformidad de diseño](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7823603694)
no activa el uso real. Requiere cotejo técnico independiente de implementación
y evidencia, y autoridad de custodia efectiva. No hay CLI, apertura de medios,
conector de identidad, emisor ni ruta de exportación. Solo datos fabricados.

El visor clásico sigue rechazando el compromiso de una selección distinta.
No pegar el compromiso de 38 en la carpeta de 11 ni viceversa. Conservar
separados paquete de revisión, expediente de atribución y respuestas.
Tras cerrar cada carpeta, preservar los bytes de configuración, compromiso
externo, cierre privado y progreso. No construir un compromiso común.

## Frontera de confianza

`tools.c04_postseal.compare_qa11` recibe los dos juegos de bytes y dos
dependencias **de custodia**: reloj efectivo UTC en segundos y resolución
autenticada del acta de la pareja exacta. La autoridad no se deserializa
del paquete. La integración externa debe, en cada consulta:

1. Verificar identidad y permiso del operador para el cotejo y autenticar
   la versión inmutable del acta, plan, inventario de originales y copias,
   grupos, taxonomía, ediciones y sus órdenes. Exigir la procedencia de la
   renovación B y asignaciones de alias originales por huella, y la selección
   A predeclarada. Verificar ambos compromisos por canal independiente y los
   sellos privados archivados. No crear los pines con los bytes a comprobar.
2. Vincular cada referencia del editor a un sujeto canónico distinto, con
   prueba externa de autoría humana y no exposición. Comprobar para **cada**
   copia el permiso individual durante la edición, su vigencia para este uso
   y posibles retiradas. Devolver únicamente permisos de esa edición. Ante
   duda, revocación, expiración o indisponibilidad, denegar. La declaración
   del editor o un hash no prueban ninguno de esos hechos.
3. Garantizar una lectura coherente de custodia y la autorización hasta
   la entrega del resultado. El segundo control local detecta cambios,
   no sustituye la coordinación de revocación, bloqueo ni registro externo.

La selección histórica ordena por alias al hacer el hash, pero el recibo se
serializa en orden de configuración. Se comprueban ambos, y el orden externo
de huellas del plan. No importa el orden de claves JSON de las filas. El
cierre debe caer dentro de su edición (máximo B 48 h, A 1 h). Una edición
caducada no se puede retomar; un cierre válido histórico solo se puede
contrastar con permiso de cotejo vigente. Ninguna renovación implícita.

## Resultado y pruebas

Antes de leer la primera hoja, se comprueba en **ambos** cierres que el
compromiso coincide con el externo, la sal tiene el formato v1 y la huella
del progreso coincide con la del cierre privado. Después se reproduce cada
compromiso por separado en RAM con su progreso, sal y recibo v1.
Solo se devuelven los [diagnósticos](C04_QUALITY.md)
en orden del plan tras validar ambos. Nunca respuestas, ZIP, recibos ni
preimágenes. La intersección se calcula por huella; una intersección parcial,
vacía o diferente de las 11 predeclaradas no es el plan y se rechaza.
Las 27 restantes no quedan revisadas. No se admite reemplazar A por un
autocontrol ni componer controles de varias personas. IoU 0,50 es diagnóstico.

`python -m pytest -q tests/test_c04_postseal.py` usa personas, imágenes
lógicas, compromisos y permisos ficticios. El cotejo es de solo lectura:
tras interrupción se reinicia con ambos originales y autoridad actual.
Fallo de cualquier comprobación implica descartar el resultado entero.
