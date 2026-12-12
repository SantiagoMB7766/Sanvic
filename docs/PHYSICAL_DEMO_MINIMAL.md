# Composición física y alternativa mínima — revisión 1

Propuesta de Santiago para #48, 11/12/2026. **Conformidad técnica condicional de
Miguel recibida; autorización conjunta de la escena pendiente.** Ver
[conformidad registrada en coordinación](https://github.com/SantiagoMB7766/Sanvic/blob/5b688685f9529249a7e0646feed356d540c923a0/READ_BEFORE_WRITE.md)
y [seguimiento #48](https://github.com/SantiagoMB7766/Sanvic/issues/48#issuecomment-7651065802).
No activa vídeo, productor operativo, fixture ni HTTP; no modifica T01 ni
`santiago-mvp-v1`.

## Entregable de código

`evaluate_physical_pipeline` compone #233/#235/#237 sobre main `2acc706`:
un único recorrido de frames, diagnóstico HSV existente y proveedor
independiente de extremos físicos → proyección métrica con error externo →
envolventes conservadoras → núcleo temporal existente. Conserva PTS,
omisiones, cobertura y cierre. Retiene hasta 256 filas de metadatos y ningún
frame en el resultado. El proveedor recibe una vista prestada de solo lectura;
sus afirmaciones son una precondición de confianza, no una autenticación.

Los coeficientes nominales calculados con la franja de **160 mm** y las dos
juntas se reutilizan como ajuste transversal. No hace falta inventar la
dimensión de baldosa. El ajuste no acredita por sí mismo el error físico,
la huella o la continuidad: `calibration_verified=False` mantiene abstención,
aunque se disponga de coeficientes y silueta. No alimentar el proveedor con
las anotaciones reservadas para evaluación ni con las cajas HSV como huella.
El diagnóstico de color nunca concede una afirmación física.

Una fuente incompleta, cola inesperada, error de proveedor/cierre, falta de
apoyo, incertidumbre de contacto o discontinuidad invalida la candidatura de
la sesión completa, incluso si hubo un cruce anterior. El resultado contiene
únicamente un candidato offline; el puente aprobado de Miguel sigue siendo
responsable de cualquier futura proyección experimental y entrega. No se
acepta este resultado directamente como fixture v1 ni `generic_test` físico.

## Qué falta en el vídeo existente

Se conservan sin repetir grabación ni replay: apoyo continuo declarado por
Santiago, dimensiones 260×70 mm, franja 160 mm, ajuste nominal desde bordes y
juntas, 33 PTS, referencia visual 30 determinadas concordantes/3 desconocidas,
y los resultados de coste/paridad de #235/#237. La referencia visual es de
desarrollo y no acredita los extremos de contacto de la botella tumbada.

Para promover esa escena hacen falta una cota física independiente válida
en todo el dominio, extremos de huella corroborados y continuidad positiva
independiente. El residuo de ajuste de bordes no sustituye esa cota. Tampoco
el diámetro de la botella permite usar su silueta elevada como contacto.
No se declara imposible recuperar esa evidencia; al corte no está disponible.

## Recuperar y revisar el expediente existente (12/12/2026)

La comprobación de solo lectura posterior a #273 (main `450c1d7`) localizó
la carpeta del proyecto y sus tres subcarpetas, pero tanto los listados
directos paginados como la búsqueda de archivos devolvieron cero medios
visibles. No demuestra eliminación, falta de autorización original ni
inexistencia de las referencias. No se ha leído ni reprocesado el vídeo.
Santiago debe comprobar la ubicación o restaurar el acceso privado al clip
ya autorizado y su expediente, sin publicar rutas, hashes privados o medios
en GitHub y sin volver a grabar por este motivo.

Al recuperar el acceso, inventariar primero la evidencia **ya existente**,
separando lo corroborado, lo nominal y lo desconocido:

| Evidencia | Cotejo antes de usarla |
|---|---|
| Medio y expediente | Correspondencia con el clip de 33 PTS, versión/procedencia y autorización local; mantener grupo y partición. |
| Referencias geométricas | Coordenadas y medidas coplanares disponibles, tolerancias externas, dominio y cota independiente de los errores físicos restantes. No deducirlos del residuo de ajuste ni inventar la dimensión de la baldosa. |
| Contacto, apoyo e identidad | Evidencia separada de silueta, color y score; extremos físicos de contacto y continuidad corroborados o desconocidos. No usar la referencia reservada como entrada del predictor. |
| Evaluación | Referencia independiente, alineación y oportunidades predeclaradas; conservar omisiones, ambigüedades, grupos y adjudicación, sin reajustar con el test. |

Si el material no acredita esas precondiciones, mantener la abstención
física y registrar qué evidencia falta. No se necesita otro ensayo sintético
para demostrar esa ausencia. Si las cotas y la huella no pueden recuperarse,
la alternativa mínima r1 sigue siendo una decisión conjunta de escena, no una
autorización de captura ni sustitución de Bottle/T01. Solo una vez satisfechas
las precondiciones y el acuerdo aplicable se plantea el cotejo del productor
y la medición integral conforme a DEC-S-PRODUCER-MEASURE r1.

La referencia de imagen existente (30 determinadas concordantes y 3
desconocidas) sigue siendo de desarrollo; las 33 observaciones no son 33
sesiones independientes. Las utilidades de evaluación de #268–#273 permiten
conservar incertidumbre y omisiones, pero no aportan por sí mismas las
referencias físicas. No cambia ningún criterio de aceptación.

## Recuperación confirmada del candidato (12/12/2026)

Seguimiento posterior a #274 (main `cda9f2f`, CI 12/12): el enlace directo
privado aportado por Santiago permite acceder al original y comprobar su
integridad. El listado directo de la raíz de Mi unidad devuelve los 23
archivos históricos (13 vídeos y 10 ZIP); los listados de las subcarpetas y
la búsqueda por padre no eran representativos de la disponibilidad. No se
han movido archivos, cambiado permisos ni publicado medios o identificadores
privados. No se establece por qué el inventario no se veía en la búsqueda.

Se recuperó el expediente candidato y se cotejaron localmente los bytes del
original y el derivado con sus hashes archivados y los hashes Drive de los
archivos descargados. FFprobe confirma 103 frames originales y 33 derivados,
base temporal 1/600 s y correspondencia íntegra de los índices originales
70..102 (base cero) con los 33 PTS relativos y nanosegundos registrados.
Separación entre observaciones de 40 a 43,333334 ms, última observación
1,335 s; no atribuir cobertura a la duración final del paquete. El derivado
tiene 720 × 700, un stream H.264, sin audio ni etiquetas personales observadas
en los metadatos de formato consultados. La inspección visual de los 33
fotogramas muestra el desplazamiento de la silueta de derecha a izquierda
sobre la franja. Esto coteja procedencia, reloj e imagen, no la huella de
contacto física, continuidad entre muestras ni la cota externa. No se
ejecutó el productor, ni se hizo nueva inferencia, escena o ensayo Aorus.

Los expedientes de cotejo histórico y estado temporal recuperados son de
desarrollo, no referencias físicas independientes de este candidato. No usar
sus anotaciones como entrada del predictor. Se mantiene la abstención física:
el original/derivado y el ajuste nominal no aportan por sí mismos extremos
de contacto corroborados ni tolerancias externas. Si no existen mediciones
independientes archivadas adicionales, elevar la decisión conjunta sobre
DEC-S-PHYSICAL-MINIMAL r1; no iniciar captura unilateral. T01 y los criterios
T02–T04/I02 permanecen intactos.

## DEC-S-PHYSICAL-MINIMAL r1 — alternativa para aprobar

Si ambas líneas concluyen que la escena anterior no permite acotar la huella,
se propone **una demo geométrica controlada con objeto plano rígido**. Cambia
el objeto de esta demostración respecto a Bottle, por lo que requiere
aceptación explícita de ambos; no sustituye el ensayo Bottle ni sus objetivos
oficiales. No grabar ni admitir nuevo material antes de ese acuerdo.

| Parte | Preparación mínima propuesta |
|---|---|
| Escena | Cámara fija, objeto plano mate de contorno conocido apoyado sobre una superficie plana; plano de marcas y espesor del objeto medidos y acotados. Sin personas, audio ni datos personales. |
| Geometría | Marca central y dos bordes paralelos; cuatro referencias coplanares medidas y puntos de comprobación adicionales que no participan en el ajuste. Documentar tolerancia de medida, píxeles, distorsión y efecto del espesor. No elegir una cota a partir del resultado deseado. |
| Proveedor | Localizar el contorno físico y sus extremos con regiones de incertidumbre conservadoras. Validar de forma independiente que corresponden a contacto/proyección de huella; si el espesor o la oclusión impiden acotarlo, abstenerse. La apariencia no certifica continuidad. |
| Continuidad | Un único objeto, plano y vista completos, sin sustitución ni oclusión. Revisión independiente de escena y secuencia; cualquier duda invalida la ventana. |
| Casos | A: lado→contacto→lado opuesto. B: movimiento sin cruce. C: hueco/oclusiones o evidencia ambigua, sin evento. D: reutiliza exactamente A para idempotencia; no se graba otra vez. |
| Presupuesto | Conservar el límite acordado de ≤256 observaciones, RSS pico ≤512 MiB y cierre ≤2 s tras retorno nativo; esta composición admite ≤2.764.800 B por frame. PTS reales conservados. Para la escena existente, conservar resolución 43.333.334 ns, hueco 80 ms, ventana 2 s y margen .08. Solo revisar el reloj efectivo si cambia la fuente; medir productor completo en el host previsto sin extrapolar Linux de desarrollo. |
| Validación | Referencia independiente congelada antes de predicción, con desconocidos y cola censurada; identidad/revisión persistente por el arnés de Miguel solo después de aprobar la conexión R3 y sus límites. |

Este lote demuestra únicamente la composición controlada. No acredita
representatividad, precisión/recall ≥90 %, tasa ≤0,5 falsos avisos/h,
cobertura ≥95 %, latencia p95 ≤2 s ni los demás criterios de T01. T02–T04 e
I01–I02 conservan sus requisitos. Tras esta demo, validar Bottle con un
protocolo propio antes de declarar alcanzados esos objetivos.

## Reparto y aprobación solicitada

Santiago: proveedor físico, calibración e incertidumbre, referencias
independientes y coste del productor completo. Miguel: punto de conexión con
el arnés existente, persistencia/revisión/idempotencia y límites operativos.
Ambos: aceptar o enmendar esta revisión, fijar escena/host y presupuestos,
cotejar la implementación candidata y mantener autorización de integración.
Los estudios audiovisuales externos de Miguel continúan separados de esta
prioridad; reutilizar expedientes y revisar derechos por archivo sin adquirir
nuevos medios desde esta línea.

## Verificación de composición

27 pruebas nuevas: ambos sentidos, negativo, nominal sin cota verificada,
contacto incierto, ausencia de proveedor, apoyo/huella/continuidad falsos
antes y después del candidato, errores de fuente/proveedor/cierre, cola
extra, PTS, dominio, cancelación, múltiples cruces y límite de 256. Las 139
pruebas previas de #233/#235/#237 pasan juntas en checkout íntegro con lock;
no es una nueva validación del vídeo ni cierre R3 independiente de esta
composición. Medidas del host de desarrollo y resultado de suite completa
se registran en la PR candidata.

En Linux x86_64/Python 3.12.16/NumPy 2.5.5/OpenCV 4.14.0, lock con hashes,
un hilo OpenCV y OpenCL desactivado: suite completa 2.672 aprobadas/5
omitidas en 104,10 s; Ruff correcto. No ONNX descargado ni inferencia neuronal
nueva. Las omisiones se conservan; no se atribuyen a cobertura física.

Comparación auxiliar en seis procesos nuevos, orden flujo/lote/lote/flujo/
flujo/lote: mismos 33 frames BGR generados en memoria, 720×700, 24 Hz, objeto
rectangular azul 70×200, x=500−round(280·i/32), y=200..399. Proveedor con
extremos conocidos por el generador, franja sintética de 160 mm entre x=268
y x=453 y juntas y=20/680, error sintético .25 mm. Perfil HSV de #235,
padding 2, escala física 320 mm, margen .08, hueco 80 ms y ventana 2 s.
No vídeo, datos de evaluación ni identidad reales. Se incluye construcción
de entradas, segmentación, proveedor, proyección y decisión en el tiempo;
se excluyen imports y ajuste único. La referencia por lote materializa todas
las imágenes antes de consumirlas; **no es el runtime anterior de Sanvic**.

| Mediana de tres procesos | Flujo prestado | Referencia materializada |
|---|---:|---:|
| Pared | 61,914 ms | 78,960 ms |
| CPU | 467,660 ms | 591,021 ms |
| Pico RSS del proceso | 91.484.160 B | 104.554.496 B |
| Payload de frames de la fuente | 1.512.000 B | 49.896.000 B |

Los seis conservan 33 observaciones, candidato (8,12,24), cobertura
1.333.333.333 ns y motivo `physical_candidate_offline`. Los rangos pared
son 58,469–64,166 y 73,945–91,981 ms; CPU 435,308–503,922 y
519,442–591,112 ms respectivamente. RSS incluye intérprete y librerías;
el payload materializado no equivale a páginas residentes. Esta comparación
acredita el coste de retener imágenes frente al consumo prestado para esta
entrada sintética; no una mejora nueva frente al motor ya streaming, ahorro
universal, presupuesto completo, energía ni rendimiento del host previsto.
No se escribió vídeo, modelo ni expediente adicional.
