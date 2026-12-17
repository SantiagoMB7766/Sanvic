# Intervalos temporales condicionados de cadenas visuales

17/12/2026. R2 offline sin consumidor. No cambia el evento T01, el proveedor
de huella, la política de contacto o el evaluador físico.

`conditional_brackets` recibe muestras ordenadas de una sola cadena
hipotética con índice, tiempo entero ns e intervalo de coordenada transversal
en mm. Dados frontera b e incertidumbre adicional simétrica e >= 0, una
muestra está estrictamente a izquierda si hi < b-e, a derecha si lo > b+e.
Las comparaciones son racionales exactas sobre los números suministrados;
no acotan errores previos de proyección ni asociación. Un intervalo que
incluye la banda no acredita lado ni contacto. Ausencia, salto de índice,
empate o hueco superior al máximo explícito cortan la cadena. Se devuelve
el intervalo entre observaciones de lados definidos consecutivos y opuestos
solo dentro de la duración máxima explícita. No se interpola el instante.
No se afirma identidad material, continuidad física, apoyo o emisión.
Coste O(n), estado auxiliar O(1), salida O(k), sin nuevas dependencias.

## Reutilización DEV

Se fijaron los escenarios adicionales 0/1/2/5/10/20/40 mm antes de
evaluarlos. Se reutilizan 1399 cadenas, 7313 muestras, 5914 enlaces y
4515 uniones exactas archivadas de A; 277 PTS de recepción cotejados con
redondeo racional nativo 1/600. Sin decodificación, ajuste, nuevas capturas
ni selección de frontera por resultados. Se usan las tres líneas nominales
235/302,5/370 mm, gap 80 ms y ventana 2 s existentes en laboratorio.
Las envolventes de entrada condicionadas a H y altura no son cotas físicas.

| Extra hipotético (mm) | Izquierda | Eje | Derecha |
| ---: | ---: | ---: | ---: |
| 0 | 11 | 19 | 13 |
| 1 | 10 | 18 | 10 |
| 2 | 9 | 14 | 7 |
| 5 | 4 | 11 | 4 |
| 10 | 2 | 8 | 4 |
| 20 | 2 | 6 | 1 |
| 40 | 0 | 0 | 0 |

Cada celda cuenta brackets de cadenas correlacionadas, no eventos.
En el eje, anchuras 83–167 ms sin margen adicional y 708–1042 ms con
20 mm adicionales. No se adopta tolerancia: 20 mm no es error medido.
Cero margen reproduce exactamente las 43 transiciones archivadas.
29379 comparaciones cadena/escenario con enumeración independiente
coinciden; conteos no crecientes en esta cuadrícula. 23 pruebas focales
locales, incluidos 600 casos pseudoaleatorios y guardias. Driver e informe
completos privados; no publicar trazas. No se ensaya un nuevo productor,
no se acredita apoyo ni se rescata C; 8/25, TEST/V4/M2 intactos.
REQ-S-T02-OBSERVABLE-INTERVAL-r1 permanece pendiente de cotejo R3.
