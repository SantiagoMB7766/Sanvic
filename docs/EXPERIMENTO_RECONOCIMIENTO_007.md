# Fase 7 · DINOv2 en escenas y sobre un catálogo ampliado

DINOv2-Small es la línea neuronal experimental de Miguel. Se conserva el
checkpoint FP32 fijado en [fase 6](EXPERIMENTO_RECONOCIMIENTO_006.md),
el encuadre completo, CLS unitario de 384 dimensiones y el prototipo medio.
El catálogo persistente y el modelo operativo conservan su compatibilidad.

## Comparación repetible

`tools.dino_corpus_study` reconstruye hasta seis catálogos de desarrollo
en un único proceso. Reutiliza el lector agrupado y `ObjectPrototypes`;
una huella de recorte se extrae una sola vez, sin escribir embeddings.
Rechaza cruces de grupo entre catálogos, cambios de bytes para un ID y
copias del mismo recorte con otro ID. Los resultados incluyen matriz de
confusión, cobertura, precisión, errores y abstenciones por categoría
y grupo. Un recorte insuficiente de consulta se cuenta como abstención.

```bash
# Entorno neuronal aislado de fase 6; el lote solo contiene desarrollo.
export HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
python -m tools.dino_corpus_study --weights "$DINO" \
  --stage baseline37="$BASELINE" --stage reinforced="$REINFORCED" \
  --stage expanded="$EXPANDED" --stage kitchen_before="$KITCHEN_BASELINE" \
  --stage context="$KITCHEN_PAD20" --stage detail="$KITCHEN_SHORT48" \
  --similarity 0.49145429360033016 --margin 0.15954938658274787
```

Los cortes, estrictamente mayores que el valor indicado, se congelaron
del catálogo anterior de 37 clases antes de medir el nuevo lote: eran el
quinto mayor coseno y el quinto mayor margen, respectivamente, entre 19
desconocidos de desarrollo. Se aplican por separado y en conjunción para
medir cómo cambia el rechazo; no se ajustan a los nuevos resultados ni
representan probabilidades. El presupuesto descriptivo anterior de 4 FA
no es una garantía al cambiar las clases o la procedencia. El test
reservado siguió cerrado.

Se separan tres comparaciones: catálogo anterior de 37 categorías,
refuerzo del mismo vocabulario con las mismas consultas y ampliación con
categorías y consultas añadidas. Para el delta pareado de ampliación se
mantienen los IDs cuya referencia no cambia. Si un producto de YCB
pasa a tener una referencia conocida, se enumera por separado. El lote
anterior se conserva tal cual aunque parte de la diferencia sea de
anotación: dos destornilladores y una espátula ya tenían categoría en la
base; martillo y candado sí se incorporaron en esta fase. De esos cinco
recortes, cuatro quedaron primeros y solo uno se aceptó por coseno.

## Corpus y resultados

Se descargaron 231 candidatos de Wikimedia Commons y 38 vistas
secundarias de Amazon Berkeley Objects (ABO): unos 220 MiB de originales,
más dos JPEG de KITchen (<1 MiB). De 126 seleccionados para
revisión, se admitieron 111 instancias declaradas en 108 grupos, 58 en
contexto. El expediente local conserva atribución, licencia, hashes y
decisiones por archivo: 93 CC BY-SA 4.0 y 18 CC BY 4.0. Se enlazaron
autores/subidores, familias de producto, instancias, SHA-256 y dHash
cercano; se descartaron 15 vínculos con lotes anteriores. Estos grupos
son una barrera contra fugas conocidas, no una prueba de independencia.
Solo se recuperaron ocho ejemplos de la partición de aprendizaje del
banco anterior, fuera de los lotes históricos comparados y sin vínculos
con sus filas. Para cada clase nueva se exigieron al menos dos grupos
de soporte y una consulta nueva en otro grupo. Quedaron **53 categorías**
(37 anteriores + 16 nuevas), por debajo del objetivo de 60–80.

**Comparación pareada.** Dos ejecuciones dieron las mismas puntuaciones
y decisiones sobre 597 recortes/transformaciones únicos. La base
reproduce exactamente los 174 resultados archivados de fase 6 con 37
clases, incluidas puntuaciones, márgenes y diferencias respecto al rival.
La base histórica de 29 clases es otra: 204 ejemplos, 166 consultas,
126/147 primeros, 112/147 aciertos aceptados, 6 errores de clase y
4/19 falsas aceptaciones en su propio corte.

La tabla usa el corte fijo de **coseno**, con cobertura sobre todas las
consultas y precisión sobre las aceptaciones. FA = falsas aceptaciones
entre desconocidos; abst. = abstenciones conocidas/desconocidas.

| Variante y consultas | Ejemplos / grupos | Primero | Acierto aceptado | Error de clase | FA | Abst. | Cobertura | Precisión |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Base 37, originales | 236 / 235 | 134/155 | 114 | 7 | 4/19 | 34/15 | 71,8 % | 91,2 % |
| Refuerzo 37, originales | 267 / 266 | 131/155 | 112 | 6 | 4/19 | 37/15 | 70,1 % | 91,8 % |
| Base 37, 169 referencias comunes | 236 / 235 | 134/155 | 114 | 7 | 3/14 | 34/11 | 73,4 % | 91,9 % |
| Refuerzo 37, 169 comunes | 267 / 266 | 131/155 | 112 | 6 | 3/14 | 37/11 | 71,6 % | 92,6 % |
| Ampliado 53, 169 comunes | 307 / 306 | 129/155 | 112 | 6 | 4/14 | 37/10 | 72,2 % | 91,8 % |
| Ampliado 53, 234 consultas | 307 / 306 | 156/191 | 121 | 6 | 7/43 | 64/36 | 57,3 % | 90,3 % |

En las 155 consultas conocidas comunes, la ampliación corrigió un
primer puesto y perdió seis. Entre las 16 consultas nuevas de las
categorías incorporadas, obtuvo 13 primeros puestos y aceptó 5 aciertos
por coseno (4 con ambos cortes). En las 234 consultas, el margen solo
dio 107 aciertos, 3 errores y 3 FA (48,3 % de cobertura, 94,7 % de
precisión); la conjunción dio 99 aciertos, 1 error y 3 FA (44,0 % y
96,1 %). Se rechazan más desconocidos a cambio de más abstenciones
conocidas (91/191 con la conjunción frente a 64/191 por coseno).

| Procedencia en catálogo ampliado | Conocidos / desconocidos | Grupos | Primero | Aciertos / errores / FA por coseno |
|---|---:|---:|---:|---:|
| Corpus primario histórico | 110 / 3 | 104 | 97 | 90 / 5 / 2 |
| YCB (referencia revisada) | 24 / 7 | 1 | 18 | 10 / 1 / 2 |
| KITchen anterior | 4 / 4 | 1 | 1 | 1 / 0 / 0 |
| Grupos añadidos en fase 5 | 14 / 0 | 14 | 11 | 8 / 0 / 0 |
| Commons fase 6 | 8 / 0 | 8 | 6 | 4 / 0 / 0 |
| Commons fase 7 | 21 / 13 | 34 | 16 | 8 / 0 / 1 |
| ABO fase 7 | 1 / 5 | 6 | 1 | 0 / 0 / 2 |
| KITchen fase 7 (mismo grupo que antes) | 9 / 11 | 1 | 6 | 0 / 0 / 0 |

**Escenas KITchen.** Se reutilizaron los ocho recortes anteriores y se
revisaron dos fotogramas públicos adicionales del visor `train`, del
[commit `2f635db`](https://github.com/KITchen-Dataset/KITchen/tree/2f635dbb74e95ff9c5e3e06eec01e6fd013923e6)
con licencia CC BY-SA 4.0 para imágenes y anotaciones. Los JPEG y el
índice se verificaron contra el Git blob publicado. Se excluyeron los
productos ya consultados y los objetos de identidad ambigua. Las dos
escenas añaden fondos de mesa distintos, rango de tamaños, recipientes
vistos en oblicuo y productos adyacentes, pero permanecen en el mismo
grupo de montaje. El control geométrico añade un 20 % del ancho y
alto a cada lado del mismo recorte, limitado por el fotograma. Cambia
juntos el fondo y el tamaño relativo del objeto; no aísla el desenfoque.
La segunda sonda reduce a 48 px el lado menor cuando excede ese tamaño,
sin añadir fondo.

| KITchen, 28 recortes / 13 conocidos / 1 grupo | Lado menor mediano | Primero | Aciertos / errores por coseno | Aciertos / errores con ambos |
|---|---:|---:|---:|---:|
| Base 37, ajustado | 100 px | 7 | 1 / 1 | 0 / 1 |
| Ampliado 53, ajustado | 100 px | 7 | 1 / 0 | 0 / 0 |
| Ampliado 53, +20 % por lado | 140 px | 7 | 1 / 0 | 1 / 0 |
| Ampliado 53, lado menor a 48 px | 48 px | 6 | 3 / 1 | 2 / 1 |

En ninguna variante se aceptó un desconocido de KITchen. Las 20 vistas
nuevas quedaron todas en abstención con el recorte ajustado. Reducir
resolución recuperó algunos aciertos aceptados pero empeoró el primer
puesto y añadió un error. No hay evidencia para elegir otro tamaño o
cambiar el encuadre. En el ampliado, `libro` quedó 0/3 primero (frente a
1/3 histórico); `telefono` quedó 3/3 primero y 0/3 aceptado; `vaso`
quedó 3/8 primero y acumula confusiones con taza y botella. El siguiente
contraste debe sumar escenas independientes para estos pares y
distractores cercanos antes de ampliar de nuevo o calibrar el rechazo.

En Apple M3, los dos procesos offline de seis variantes tardaron
22,21–22,49 s de pared, con máximos RSS de 680,6–687,4 MiB según
`/usr/bin/time -l`. Incluye lectura, carga, extracción e informe; no
mide coste marginal por frame, energía ni convivencia con el motor.

### Soporte y matriz dispersa del catálogo ampliado

Cada categoría tiene tantos grupos de soporte como ejemplos; un grupo
aporta a dos categorías. El acierto aceptado es la diagonal de la matriz
al corte de coseno. Las demás celdas aceptadas se indican bajo la tabla;
el resto de cada fila corresponde a abstenciones.

| Referencia | Ejemplos | Consultas / grupos | Primero | Acierto aceptado |
|---|---:|---:|---:|---:|
| alicates | 2 | 1 / 1 | 0 | 0 |
| auriculares | 20 | 6 / 6 | 6 | 6 |
| balanza | 2 | 1 / 1 | 1 | 0 |
| bandeja | 3 | 1 / 1 | 0 | 0 |
| botella | 17 | 7 / 7 | 6 | 5 |
| cable | 3 | 6 / 6 | 6 | 6 |
| caja | 4 | 7 / 4 | 4 | 3 |
| calculadora | 6 | 3 / 3 | 3 | 3 |
| camara | 2 | 1 / 1 | 1 | 0 |
| candado | 3 | 2 / 2 | 2 | 0 |
| cargador | 5 | 17 / 16 | 12 | 11 |
| carpeta | 3 | 1 / 1 | 1 | 0 |
| cartera | 13 | 3 / 3 | 3 | 3 |
| cepillo_dientes | 2 | 1 / 1 | 0 | 0 |
| cinta_metrica | 2 | 1 / 1 | 1 | 0 |
| cuaderno | 5 | 2 / 2 | 1 | 1 |
| cubo | 3 | 1 / 1 | 1 | 0 |
| cuchara | 3 | 3 / 3 | 1 | 1 |
| cuenco | 8 | 8 / 6 | 5 | 4 |
| destornillador | 2 | 3 / 2 | 2 | 1 |
| espatula | 2 | 2 / 2 | 1 | 1 |
| gafas | 3 | 2 / 2 | 2 | 2 |
| gorra | 2 | 1 / 1 | 1 | 0 |
| grapadora | 3 | 1 / 1 | 1 | 1 |
| jarra | 2 | 2 / 2 | 1 | 0 |
| lata | 10 | 12 / 7 | 10 | 5 |
| libro | 5 | 3 / 3 | 0 | 0 |
| linterna | 3 | 1 / 1 | 1 | 1 |
| llaves | 4 | 5 / 5 | 5 | 3 |
| lupa | 3 | 1 / 1 | 1 | 1 |
| mando | 2 | 4 / 3 | 3 | 3 |
| martillo | 3 | 2 / 2 | 1 | 0 |
| memoria_usb | 3 | 1 / 1 | 1 | 1 |
| mochila | 20 | 6 / 6 | 6 | 6 |
| multimetro | 2 | 1 / 1 | 1 | 1 |
| nivel | 2 | 1 / 1 | 1 | 0 |
| paraguas | 3 | 7 / 3 | 7 | 7 |
| pelota | 4 | 9 / 4 | 9 | 7 |
| plato | 12 | 5 / 5 | 5 | 2 |
| pluma | 2 | 1 / 1 | 1 | 0 |
| portatil | 5 | 3 / 2 | 2 | 2 |
| raton | 7 | 3 / 3 | 3 | 3 |
| reloj | 23 | 8 / 8 | 8 | 7 |
| rollo_cinta | 3 | 1 / 1 | 1 | 1 |
| tabla_cortar | 3 | 1 / 1 | 1 | 0 |
| tarro | 3 | 1 / 1 | 1 | 1 |
| taza | 13 | 6 / 6 | 5 | 4 |
| teclado | 5 | 3 / 3 | 3 | 3 |
| telefono | 6 | 3 / 3 | 3 | 0 |
| tijeras | 4 | 4 / 4 | 4 | 4 |
| tornillo | 2 | 1 / 1 | 1 | 1 |
| vaso | 14 | 8 / 5 | 3 | 3 |
| zapato | 21 | 7 / 7 | 7 | 7 |
| desconocido | — | 43 / 21 | — | — |

Celdas fuera de la diagonal (referencia → predicción): botella → vaso,
cargador → raton, cuchara → espatula, cuenco → plato, mando →
calculadora y taza → vaso, un caso cada una. Desconocido → vaso (2);
desconocido → lata, memoria_usb, telefono, mochila y multimetro (1 cada
una). El JSON local conserva las matrices de coseno, margen y conjunción,
incluidas abstenciones, junto con los conteos por clase y grupo.

## Acuerdos pendientes

[DEC-M-DINO-CATALOG r1 y DEC-M-SEMANTIC-RECROP r1](https://github.com/SantiagoMB7766/Sanvic/blob/39f9bee17b932e6ebd60a1c1d52ee7a89f630015/READ_BEFORE_WRITE.md#7-registro-activo)
están en revisión R3. Persistencia reutilizaría las transacciones y la
recuperación POSIX, con identidad de modelo y espacio de embeddings
incompatibles gestionados en archivos separados. El acoplamiento al
detector propone clasificar un recorte del mismo frame y reconsiderar
ante incertidumbre, cambio de apariencia o pérdida de continuidad. Un
resultado semántico nunca acredita seguimiento, continuidad física ni
evento. Los 661,6 MiB de RSS de fase 6 corresponden a un proceso de
laboratorio distinto; exceden los 512 MiB de la demo física y no sirven
como medición del presupuesto conjunto. Ninguna propuesta se implementó.
