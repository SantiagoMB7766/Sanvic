# Decisión física offline — candidato #48

Preparación R3, 11/12/2026. Reutiliza el OfflineCrossing integrado; no sustituye #235 ni el productor exclusivamente sintético de #230/#231. No captura, inferencia, persistencia, fixture ni HTTP. El resultado candidate es interno, no evento wire aprobado. Las banderas de evidencia son afirmaciones de un proveedor externo de confianza, no verificadas por este núcleo; no admitir datos arbitrarios como prueba. El productor físico completo deberá derivar sus predicciones independientemente y contrastarlas con referencias reservadas, no usar las referencias como predicciones.

## Cancelación durante la lectura

Si la lectura propaga `asyncio.CancelledError`, se cierra la fuente y
se conserva la cancelación, incluso si ya se había observado un candidato.
Si el cierre lanza además una excepción ordinaria, se conserva como causa
explícita de la cancelación. El fallo aislado de cierre se propaga por sí
solo. Ninguno de estos casos devuelve una decisión o una sesión completa.

## Geometría e incertidumbre

Se requiere una huella conectada del objeto sobre el plano de apoyo, una normal a la frontera y escala positiva S en milímetros, calibración y continuidad corroboradas por separado. Sean los extremos reales l y h con l en [a,b], h en [c,d], l<=h. La envolvente exterior [a,d] contiene todas las proyecciones posibles; la interior [b,c], si existe, es común a ellas bajo hipótesis de proyección conectada. Para lado, usar la exterior si excluye cero; para contacto con la frontera, exigir b<=0<=c y usar la interior. Si la exterior incluye cero pero la interior no lo garantiza, abstención. No atribuir contacto al solapamiento de silueta, ni a un intervalo de confianza estadística, ni a una declaración de apoyo. Normalizar por S con redondeo exterior para el lado e interior para contacto; si el redondeo de un lado alcanza cero, abstenerse para no fabricar contacto. No clipping de huella fuera de la extensión calibrada. El identificador de calibración no valida autenticidad, suficiencia ni alineación espacial.

El núcleo usa reloj video_position/reported, PTS originales estrictamente ordenados, índices consecutivos y agenda preflightada de hasta 256 observaciones. Conservar huecos, abstenciones, cierre y ausencia de calibración; un candidato solo con sesión completa, un único cruce, sin ninguna abstención, source_closed declarado por llamante y evidencia suficiente en todas las observaciones. Cobertura es suma de pares adyacentes con evidencia externa admitida; no cobertura de cola, no estimar instante interpolado. El núcleo temporal es O(1) por observación, estado constante y hasta 128 intervalos de cobertura disjunta para 256 observaciones; no retiene frames. No consume modelos, red ni dependencias nuevas. No se afirma calidad física ni aceptación de criterios.

## Ensayo focal

28/28 pruebas nuevas y compileall locales, CPython 3.13.5 Linux x86_64. Se reconstruyó localmente OfflineCrossing exacto (blob c07cb4412d868d6faecf8da42213dc86e01a9d00) y el subconjunto de primitivas temporales necesario (no módulo temporal completo ni checkout/lock oficial por DNS). Pruebas de ambos sentidos, apoyo/continuidad/huella ausentes antes y después del candidato, contacto incierto, hueco, ventana, múltiples candidatos, cancelación, agenda, errores de fuente, cierre y extremos numéricos. La suite integral/CI del repositorio sigue requerida. No repetir pruebas acreditadas de #235.

## Caso privado real (diagnóstico de abstención, no productor completo)

ZIP previamente autorizado recuperado en sesión anterior y disponible en entorno de trabajo: CRC correcto y hash del vídeo coincide con expediente. Se decodificó una vez el derivado de 33 frames, 720x700 BGR, CAP_FFMPEG; PTS backend convertidos por ratio binario exacto a ns, cotejados con agenda del expediente. Por cada observación se suministró footprint=None, apoyo declarado por fundador y continuidad/huella no corroboradas (False); sin escala o calibración. No se utilizó el replay de silueta como entrada física ni se generó predicción de huella. Agotamiento del generador de laboratorio declarado source_closed por llamante, no certificado de EOF nativo. 33/33 PTS, 33 abstenciones, cero candidatos, cobertura de evidencia física 0, motivo calibration_missing. No es un negativo físico ni una omisión medida frente a referencia de test.

Una pasada Linux x86_64, Python3.13.5, OpenCV4.13.0, un hilo OpenCV solicitado/efectivo, OpenCL off; pared decodificación+puerta+cierre 71,184304 ms, CPU misma ventana 332,944658 ms, pico RSS proceso 138043392 B, release 0,930232 ms. Excluye preparación previa de ZIP del tiempo y CPU, no del RSS. No incluye segmentación ni proveedor de huella, no host objetivo ni presupuesto completo ni medición energética. Vídeo temporal eliminado al salir; no publicar medios, hashes, coordenadas ni referencias privadas.

## Requisito pendiente de escena

La botella aparece tumbada sobre el suelo, franja roja fija y silueta superior visible; el fundador confirmó apoyo continuo. La silueta puede ocultar la huella y no determina escala física o paralaje. Para obtener una normal calibrada del suelo: recuperar dimensiones métricas de referencias coplanares ya visibles (por ejemplo cuatro intersecciones no colineales de juntas de suelo con distancias medidas y geometría conocida); medir una longitud de la franja ayuda, pero no basta por sí sola para determinar homografía y error de perspectiva. Para estimar la huella, documentar dimensiones, posición tumbada y geometría de contacto del objeto, o usar observación independiente que permita acotar ambos extremos. La declaración de apoyo no determina huella ni identidad entre fotogramas. No inventar escala, verticalidad de cámara o contactos. No pedir otro vídeo por defecto; si no se puede recuperar calibración/reference fiable de esta escena, mantener abstención y evaluar una nueva escena autorizada solo con acuerdo. Falta proveedor físico, evaluación independiente y host previsto; no activar POST ni cerrar T02–T04/I01–I02.

## Proyección métrica conservadora de extremos (11/12)

`PlaneProjection` conecta regiones localizadas de los extremos físicos de una huella con `FootprintEnvelope`, sin usar cajas de silueta. Se parte de una distancia firmada en mm sobre plano calibrado, g(x,y)=(a x+b y+c)/(d x+e y+f), dominio rectangular cerrado y cota uniforme absoluta de error suministrada por evidencia externa. No estima ni certifica la calibración. Una homografía métrica y normal unitaria a frontera permite componer esa función; hace falta verificar geometría y error (incluida distorsión) en todo el dominio, no tratar residuo de ajuste como cota garantizada.

Si denominador positivo en las cuatro esquinas del dominio, es positivo en todo él. Para punto convexo de las esquinas de una región, g es combinación convexa de sus valores con pesos proporcionales a los denominadores. Por ello los extremos están en esquinas. Se evalúan cuatro por región, ensanchan por error externo y redondean hacia fuera al convertir a float64; fracciones exactas de los valores binarios almacenados evitan error numérico de evaluación. Cálculo de tamaño constante respecto al número de píxeles, sin matrices de imagen ni dependencias nuevas. Dos regiones deben contener los extremos físicos respectivos; si su orden no está garantizado, dominio excedido, resultado no representable o evidencia insuficiente, no fabricar huella. No invertir extremos, extrapolar ni imputar escala. Entrada física no obtenida del vídeo actual.

21/21 pruebas nuevas locales, incluidas 2.485 comparaciones puntuales exactas en una región sintética, afinidad/perspectiva, dominio, polos, subnormales, límites no representables, orden ambiguo y conexión con #237 para cruces en ambos sentidos. Compileall correcto. Dependencias locales: blobs exactos offline_physical_decision y OfflineCrossing; primitivas temporales reconstruidas como en ensayo anterior, no checkout/lock completo por DNS. CI completa del nuevo head requerida. No repetir pruebas de #235 ni el replay real sin medidas nuevas.

Microensayo sintético (no productor): tres procesos Linux x86_64/Python 3.13.5, 256 pares de regiones por proceso, coeficientes (2,-3,10,.125,.25,1), dominio (0,0,100,100), error .01 mm; i=0..255, x=10+i%30; rectángulos (x,50,x+.2,50.2) y (x+40,20,x+40.2,20.2). Todos producen envolventes. p50 por par 61493/62679/61708 ns, p95 93921/139821/92159 ns, pared de las 256 operaciones 17486380/19747339/17460050 ns, CPU 17485962/19746657/17458211 ns, pico RSS de proceso 98058240/98189312/98070528 B (incluye intérprete/entorno, no incremento del algoritmo). Sin captura ni inferencia neuronal ni host previsto; no ahorro comparativo ni energía acreditados. No nuevos archivos privados, no evento/POST ni criterios cerrados. Siguiente dependencia: medidas físicas y proveedor de extremos con error corroborado; no aceptar etiquetas de referencia como inferencia.

## Medidas reales del fundador y diagnóstico de banda (11/12)

Fundador confirma longitud de botella 260 mm, diámetro 70 mm y ancho franja roja 160 mm; baldosa sin medida. No se asigna tolerancia instrumental. Se recuperó el derivado privado existente y se verificó CRC/hash frente a expediente; no copiar medios. Inspección directa de primer frame: botella tumbada, suelo y juntas visibles. Se calculó máscara roja HSV H<=10 o H>=170, S>=100,V>=60, en filas interiores 20..679 del primer frame (botella disjunta de franja), exigiendo >100 píxeles rojos por fila y densidad >=.95 entre extremos. Ancho aparente mínimo/mediano/máximo 182/185/188 px. Envolvente global de ambos bordes, padding descriptivo 2 px, rango de anchuras 172..198 px. Cociente nominal 160/185 = .864865 mm/px, rango descriptivo .808081.. .930233, no intervalo de error físico calibrado. Junta horizontal visible separada aproximadamente 275 px: bajo hipótesis no validada de escala isotrópica/perpendicular equivale a 237,8 mm, no dimensión acreditada de baldosa. Máscara azul de primer frame 94×310 px, equivalentes nominales 81,3×268,1 mm, discrepantes con 70×260 mm; no transferir escala del suelo a silueta elevada.

La anchura conocida no identifica una homografía métrica completa. A lo largo de una transversal, para coordenada de imagen normalizada u entre bordes, la familia t=W*u/(r+(1-r)*u), r>0, conserva ambos extremos métricos 0,W pero sitúa el punto medio físico en u=r/(1+r). Sin acotar r, el centro de imagen no acredita el centro físico. No sustituir esta falta por dimensión de botella o de baldosa supuesta. `StripEnvelope` conserva bandas exteriores de ambos bordes y admite izquierda/derecha/interior solo cuando toda la proyección proporcionada está estrictamente separada de las incertidumbres pertinentes. Intersección, ausencia o borde: unknown. Este es diagnóstico ordinal de imagen: si el contacto proyectado estuviera contenido en una silueta exterior completa y los bordes de plano fueran válidos, interior implicaría pertenencia a la banda; HSV no acredita esas precondiciones. No es contacto con línea central ni evento #48, no modifica #237 gate ni criterios.

Ensayo de desarrollo de una pasada usando el perfil #235 (misma máscara azul, proyección padded, convertir bounds normalizados a píxeles); 33/33 PTS concordantes, 7 derecha, 4 interior, 10 izquierda, 12 desconocidos; secuencia agrupada 7 derecha/6 desconocidos/4 interior/6 desconocidos/10 izquierda. No se reetiquetó referencia manual, no se midieron falsos candidatos ni omisiones físicas sin referencia de huella. No se ejecutó productor físico ni POST. Linux x86_64, un hilo OpenCV, OpenCL off; p50 de segmentación + clasificación frames posteriores al primero 1,477419 ms, p95 lineal 1,941436 ms, pared 99,115939 ms, CPU 332,081059 ms incluyendo primera estimación de bordes y cierre, RSS 141307904 B, release 1,08012 ms. Una pasada exploratoria, no ahorro comparativo, host objetivo ni energía. 23/23 nuevas pruebas focales y compileall (módulo stdlib autónomo), hashes verificados. No publicar coordenadas exactas, imágenes ni hashes de medios; sin nuevos archivos Drive. Siguiente: recuperar otra referencia coplanar independiente si existe y corroborar huella/continuidad; no repetir vídeos por defecto, no cerrar T02–T04/I01–I02.

## Homografía transversal nominal desde juntas del suelo (11/12)

La dimensión de la baldosa no es necesaria para un ajuste transversal si dos bordes de franja de separación perpendicular conocida W y dos juntas auxiliares forman dos pares paralelos coplanares, y se admite cámara proyectiva sin distorsión no modelada. Cuatro intersecciones ordenadas se asignan a (-W/2,0),(W/2,0),(W/2,1),(-W/2,1). La coordenada longitudinal es auxiliar arbitraria, no mm ni tamaño de baldosa; las juntas no necesitan ser perpendiculares. Se resuelve una vez el sistema 8×8 con fracciones exactas (h33=1), se devuelven seis coeficientes float nominales de distancia firmada. `nominal_strip_coefficients` exige cuadrilátero convexo, dominio, ancho 1..1e6 mm, ausencia de polo antes/después de redondear y residuo de anclas tras conversión <=W/1e9. Este último es control numérico, no error físico. Rechaza casos singulares, incluido ajuste incompatible con h33=1. No produce `PlaneProjection` certificada: se requiere cota externa que incluya medidas, coplanaridad/paralelismo, distorsión, localización y redondeo en todo el dominio, no solo anclas.

12 pruebas nuevas locales (121 puntos de perspectiva generada, caso afín oblicuo, presupuesto sintético incluyendo redondeo, degeneración, límites y polo), compileall; módulo anterior exacto 82a7852 y módulo ampliado 7546ad0. Se ejecutaron solo pruebas nuevas en archivo local separado, importando una sustitución de FootprintEnvelope que no se usa en ellas; no checkout ni lock completo (DNS). CI requerida; no se atribuye suite anterior a head nuevo. Una primera expectativa del test sintético se corrigió para incluir 1e-10 mm de redondeo en cota, como exige contrato; no es error real de escena.

Primer frame privado existente (sin repetir vídeo): 660 filas de máscara roja admitidas con perfil ya usado; ajuste lineal de bordes x(y), residuos absolutos máximos 2,281/2,113 px. Dos juntas transversales visibles seleccionadas aproximadamente a ojo y prolongadas hasta los bordes; modelo condicional, no referencias instrumentadas. Con 160 mm nominales y las hipótesis anteriores, ajuste válido sin polo en dominio de imagen, cociente mínimo/máximo de denominador .973456; diferencia entre centro nominal proyectivo y promedio de bordes ajustados .089 px aproximadamente en tres alturas de ejemplo. Es concordancia bajo el modelo, no cota de error ni calibración completa. No se publican coordenadas privadas ni valores individuales de juntas. 100 ajustes del mismo cuadrilátero, Linux/Python3.13.5, p50 .871475 ms, p95 por rango más cercano .924224 ms; coste inicial, no por fotograma. No comparación de ahorro ni medida de energía. No ejecutar gate físico con cota cero o error supuesto; falta validación geométrica independiente y localización de huella física, continuidad y hardware objetivo. No nuevo medio ni evento, no POST ni criterio cerrado.

## Optimización exacta de proyección — 11/12/2026

El cociente P/Q no cambia si los seis coeficientes se multiplican por el mismo entero positivo. Las entradas admitidas son int y float finitos, por tanto fracciones diádicas. Se usa el mayor denominador de coeficiente (todos los demás lo dividen), una vez al construir PlaneProjection. En cada esquina, para x=X/U e y=Y/V, se evalúan los numeradores enteros con X*V, Y*U y U*V. Se crean solo cuatro Fraction para los cocientes finales; se conservan min/max, validación de dominio/polo, cota externa, conversión con nextafter hacia fuera y abstención por overflow. No se convierte a float antes de determinar extremos ni se usa una aproximación. No cambia nominal_strip_coefficients ni el proveedor/gate físico.

12/12 nuevas pruebas (2.560 rectángulos pseudoaleatorios en cinco semillas, seis extremos adicionales y control de frontera/entrada), compileall; referencia independiente Fraction con cotejo de bytes binary64 y casos de cancelación, subnormales, enteros mayores que 2^53, polo próximo, overflow y signo de cero. Cotejo adicional directo 4.096/4.096 intervalos byte a byte contra el módulo anterior exacto 7546ad07e63b8d7e51abdddcd60386c03d270295. Módulo candidato 6f4b0fd93585c01b726becce4cb6b66447eea61e; tests 3b9d57b0865e0df81f53263fc6994436cd702fe2. Linux x86_64/Python 3.13.5/pytest 9.0.2; import FootprintEnvelope sustituido, no ejercitado. Sin checkout/lock completo por DNS, ni CLI, Ruff o auditoría local; CI requerida. No se repiten las pruebas acreditadas de Aorus ni el vídeo.

Microensayo con 4.096 rectángulos, mismo dominio (0,0,1280,720), coeficientes (0.873216,-0.024871,-80.521,0.000172,-0.000124,1.0), error .1, random.Random(20261211), por rectángulo dos uniformes ordenados x en 0..1280 y dos y en 0..720; x1=x0 cada 7 e y1=y0 cada 11 (índice desde cero). Calentar 256 consultas; medir 4.096 llamadas con una calibración reutilizada, cinco procesos por variante, orden alterno. Medir aparte 4.096 construcciones. Digest idéntico de intervalos struct.pack('!dd', *r) concatenados: 29c0c5f3b029b116afefa34a9096f3bd74e06af0f44e79a7980a8267ee899b4f.

| Mediana de cinco pasadas | Anterior | Candidato | Diferencia |
| --- | ---: | ---: | ---: |
| CPU proyección, ms/4096 | 179,288 | 78,561 | -56,18 % |
| Pared proyección, ms/4096 | 179,322 | 78,652 | -56,14 % |
| CPU construcción, ms/4096 | 79,123 | 84,447 | +6,73 % |

CPU por pasada anterior: 196,673/176,042/179,288/169,823/179,610 ms; candidato: 78,213/80,168/78,561/80,092/77,551 ms. Pared anterior: 196,676/177,541/179,322/169,835/179,608 ms; candidato: 78,212/80,168/78,652/80,175/77,550 ms. Mejora amortizada si se reutiliza la calibración, no ahorro universal. No se midieron RSS, energía, captura, inferencia ni FPS Aorus, y no acredita huella/calibración física, proveedor completo, criterios o aceptación de escenas.


## Composición experimental de bloques (T02)

`evaluate_physical_evidence_blocks_lab` reutiliza exactamente el núcleo de
decisión de la API anterior: agenda con origen e índice globales, un único
candidato y guardia de abstenciones/fallo/cola al final. No cierra ni reinicia
el estado entre bloques. Máximo explícito de 16 bloques de hasta 256 PTS
cada uno: memoria de agenda y cobertura acotada (hasta 4096 observaciones
y 2048 intervalos), sin retener imágenes. La API anterior conserva el
límite de 256 y los consumidores/evaluadores/contratos compartidos no se
amplían. Es un laboratorio offline, no un productor conectado al runtime.
La fuente debe comprobar el EOF nativo y las afirmaciones físicas; la
función no autentica esas pruebas. Sin calibración o huella corroboradas,
el resultado sigue siendo abstención, no un negativo físico.

## Evaluación offline de una sesión repartida en bloques

`assess_physical_blocks_lab` conecta el productor experimental con las
métricas temporales T03 y el diagnóstico de abstención T04. El evaluador
clásico `assess_physical` conserva su límite de 256 muestras. En ambos
casos hay una ventana por sesión y una decisión global. Un cambio de
bloque no reinicia el reloj ni aporta otra muestra independiente.

Preparar por separado el plan congelado y la predicción. El plan debe
incluir las sesiones sin salida. La agenda de la predicción procede del
registro del productor, nunca de reconstruirla a partir de la referencia.

```python
from sanvic.offline_physical_trial import BlockPlan, PhysicalRun, assess_physical_blocks_lab

plans = (BlockPlan(trial, blocks) for trial, blocks in frozen_sessions)
runs = (PhysicalRun(session, times, decision) for session, times, decision in recorded_runs)
report = assess_physical_blocks_lab(plans, runs, tolerance_ns=declared_tolerance_ns)
metrics = report.assessment.total
delays = report.assessment.delay_by_group(percentile=95)
```

Ambas entradas deben estar ordenadas por identificador de sesión. El plan
admite hasta 16 bloques de 1–256 marcas cada uno. Los tiempos globales
empiezan en cero, crecen estrictamente y terminan antes del final de la
ventana. La secuencia completa debe coincidir con la agenda registrada,
aunque el transporte la haya dividido de otra manera. La cobertura solo
admite extremos observados. El evaluador comprueba esta condición mediante
búsqueda binaria sobre el prefijo observado, sin copiarlo en un conjunto.

`report.outcomes` separa las ventanas positivas, negativas y ambiguas.
Cada una aporta exactamente una entrada y se omiten los contadores nulos:

| Estado | Interpretación |
|---|---|
| `missing` | No llegó una predicción para esa sesión. |
| `incomplete` | La ejecución no se completó, por ejemplo por cancelación. |
| `calibration_missing` | Sin calibración. Todas las observaciones quedaron en abstención. |
| `evidence_incomplete` | La sesión terminó con abstenciones por falta de evidencia. |
| `multiple_candidates` | El productor descartó una salida no única. |
| `no_candidate` | Sesión completa sin candidato ni abstenciones. |
| `candidate` | Hay una propuesta. Su dirección, tiempo y cobertura determinan la puntuación. |

En una ventana ambigua, emitir un candidato sigue siendo una infracción.
En una positiva sin candidato se conserva la omisión. Una sesión ausente
o cancelada no demuestra una abstención correcta. Estos contadores describen
el resultado del productor. No autentican el origen ni el cierre de la fuente
y no certifican calibración, independencia o eficacia.

Prueba reproducible con agendas generadas, sin vídeos ni modelos:

```bash
python -m pytest -q tests/test_physical_block_assessment.py tests/test_offline_physical_trial.py tests/test_physical_tracking_lab.py
```
