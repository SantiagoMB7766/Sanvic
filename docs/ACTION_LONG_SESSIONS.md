# Sesiones largas, transporte privado y exposición original

## Estado del cotejo real · 14/12

Los tres originales autorizados se recuperaron completos por la sesión privada
existente y se volvieron a verificar contra el expediente conservado. La
transferencia está resuelta en el entorno de Santiago. No se piden nuevas tomas
ni se conservan copias adicionales de los originales. El fundador confirma que
TRAIN, DEV y TEST son tres tomas independientes: se adjudica una unidad de
grabación por partición, sin afirmar diversidad de escenarios o independencia
estadística de cada cuadro.

Miguel aceptó DEC-S-LONG-SESSION r2 y publicó #299 `70365d5c`, sobre #290
`6794f0c`. Reutiliza el blob exacto del normalizador #298. Santiago cotejó
su plan con la agenda completa ya persistida. derive/probe/_display_matrix
son literalmente iguales al head anterior: se reutilizaron 30 verificaciones
y se completaron las dos restantes con 70365d5c. Tras el reinicio se reconstruyó
el paquete en una pasada por original: los 32 MP4 coinciden byte por byte con
esos resultados y se releyeron por PyAV 19.1, PhysicalVideoSource y mapa v1.
Todos los originales permanecen inalterados.

| Partición | Cuadros codificados/releídos | Segmentos | Costuras técnicas (ns) | Cola técnica (ns) |
|---|---:|---:|---:|---:|
| TRAIN | 2.893 | 12 | 458.333.337 | 40.000.000 |
| DEV | 2.416 | 10 | 375.000.003 | 40.000.000 |
| TEST | 2.323 | 10 | 375.000.003 | 40.000.000 |

Los 7.632 índices aparecen exactamente una vez, sin solapes ni descartes.
Cada mapa conserva el original, el índice inicial y todos los PTS absolutos;
el reloj local relecto coincide exactamente con su resta, sin tolerancia ni
interpolación. El plan elige orígenes enteros/pares en ns: se resuelve la
discrepancia de hasta 1 ns del plan fijo de 256. Longitudes 35..256; todos los
inicios caben en first≤4.096. Las costuras del plan nuevo suman
**1.208.333.343 ns**, distintas del plan inicial **1.208.333.330 ns**.
Prefijo 0 y cola total 120.000.000 ns se conservan por separado. Su suma con
los interiores es exactamente el límite temporal técnico de los originales;
**no es exposición revisada ni cobertura observada acreditada**. Una costura
de archivo tampoco establece un corte físico. Conservar referencias completas,
FN, calentamiento y desconocidos al evaluar.

Cada derivado es 720×1280, sin matriz residual que vuelva a girar los píxeles;
orientation.json registra matriz completa y dimensiones originales. La
transformación ortogonal previa a reducir usa #298; MPEG4 y reducción espacial
son con pérdida y todavía no tienen comparación de calidad neuronal. Las
pruebas generadas/oráculos de orientación acreditadas se conservan.

Preparación completa secuencial, Linux x86_64/Python 3.12.16/OpenCV 4.14/
PyAV 19.1.0: **414.668 s pared, 609.703 s CPU, 397,848,576 B RSS máximo
del proceso completo**. Incluye hashes, codificación y las relecturas, en una pasada por original; no descarga, entrenamiento,
inferencia, empaquetado ni presupuesto Aorus. Coste de una ejecución técnica,
sin repeticiones ni comparación pareada de rendimiento global. El recorrido privado evita releer prefijos: 7.632 cuadros de original frente
a 47.266 que recorre derive por separado, con los mismos 32 MP4 exactos. Son
39.634 iteraciones evitadas; no un porcentaje de ahorro CPU. Se usó solo para
preparar este paquete, sin cambiar rutas de Miguel ni defaults. No es una
comparación pareada de tiempo entre hosts o con inferencia.

Los MP4 suman **124,295,707 B**, con mapas y matrices privados. No se han
materializado los 21.100.953.600 B de BGR que producirían todos los cuadros
a 720p. Se conserva un solo paquete técnico privado de derivados para
reutilizar esta preparación costosa; los originales permanecen en Drive.
Esto no demuestra igual eficacia ni autoriza sustituir o borrar originales.

18 focales del head 70365d5c, incluida la corrección DP y admisión/aislamiento,
suite del head #299 **3550 aprobadas/7 omitidas**, CLI 300/58, Ruff, pip check
y auditoría estricta correctos. La composición propia #298 con #289/#295
conserva 3655/7 con el ensamblado de evaluación descrito abajo. La inspección visual de custodia ha comenzado; no hay referencias de acciones
adjudicadas/selladas ni predicciones o puntuaciones TEST consultadas, y no
se ha entrenado otra cabeza.

## Admisión técnica y anotación pendiente

check_sources de 70365d5c acepta los 32 clips del borrador y los 10 TEST en
custodia separada. Seis corrupciones independientes de grupo/sesión/partición,
índices, digest y PTS son rechazadas. El importador real acepta los 32 clips y los 7.632 cuadros, con 32 inicios;
todos los estados se declaran ambiguous y no se escribe ningún BGR. La
validación de entrenamiento sigue sin ventanas útiles, como corresponde a
un borrador no adjudicado. Las marcas permanecen vacías: ningún
estado visible/acción se ha inventado para pasar. No es un export completo
listo para entrenar ni una adjudicación de continuidad. El paquete privado
contiene MP4, mapas/matrices, borradores y evidencia, sin referencias/scores TEST.

La subida del conector rechazó el ZIP por su límite real de 100 MiB. Se conservó
un único paquete completo mediante la sesión privada existente del navegador;
tamaño y SHA-256 cotejados con metadatos de Drive, solo propietario al conservarlo. Después el fundador autorizó compartir
únicamente ese ZIP con la cuenta concreta de Miguel como lector; permiso
cotejado, sin abrir la carpeta o las referencias. El expediente privado conserva el localizador y la huella;
no se publican en GitHub. Si Miguel no tiene acceso, usar su cuenta Google
explícitamente autorizada como lector del archivo, no abrir toda la carpeta.

Santiago debe terminar la adjudicación y sellar las referencias de acciones y
exposición TEST bajo custodia independiente antes de scores. El expediente
técnico y su hash no son ese sello. Después Miguel ajusta solo TRAIN/DEV,
congela cabeza/perfil y entrega predicciones; Santiago coteja entradas y
referencias iguales con alternativas compatibles, preserva denominadores/FN
y mide calidad y recursos. No cerrar #280 antes de esos criterios.

## Evaluación independiente de todo el original

sanvic.offline_action_segment_evaluation.assemble_dino_original_trial reúne
replays ya autenticados con OriginalTimeline y SegmentMap del auditor #296.
Conserva las referencias y exposición independientes completas del original;
no las recorta a archivos, no une predicciones y no rellena costuras, cola,
calentamiento o huecos. Una selección parcial o vacía conserva FN y duración.
Los cortes físicos se adjudican independientemente y se aplican con el
partition_action_trial existente; nunca se deducen de un límite de archivo.

Tras verificar sellos y hashes, proporcionar reference y original.reviewed de
la custodia del original, no su unión recortada de exports por segmento:

```python
combined = assemble_dino_original_trial(original, maps, replays, reference)
report = evaluate_action_trial(combined.trial)
```

La frase «costuras fuera de exposición revisada» del manual de preparación
solo describe lo que representa el export por partes. No permite retirar
exposición que la custodia haya revisado en el original. Donde no exista
adjudicación, conservar desconocido; no inventar exposición ni fondo.

18 focales nuevas: acción cruzando costura conserva FN y denominador frente
a ActionTrial original directo, selección parcial/vacía, replays reordenados,
PTS mayores de 2^53 y rechazos de identidad, mezcla, solape, retiming,
cobertura/predicción fuera de parte y límites. 54 focales con las regresiones
de segmentos/replay; suite 3655/7, CLI 300/58, Ruff, pip check y auditoría
estricta correctos. No modelo o vídeo abierto por este módulo puro; no cambia
matching, umbrales, contratos ni defaults y no mide eficacia real.

Los apartados siguientes conservan la receta de transporte y auditoría #296.

## Transporte reversible, sin recodificación

`tools.private_transfer` usa exclusivamente la biblioteca estándar de Python.
No contacta con Drive ni cambia permisos. El emisor necesita acceso local
autorizado a los originales. Divide sus bytes en partes de hasta 128 MiB,
con un manifiesto privado de orden, tamaños y SHA-256 por parte y original.
No son clips reproducibles ni selecciones temporales. Copiar exactamente
esas partes y el manifiesto por el canal privado ya autorizado permite
descargarlas individualmente bajo el límite del conector. No unirlas en
un ZIP mayor de 256 MiB para transferirlas.

Desde el checkout de esta candidatura, en PowerShell, con rutas privadas
locales nuevas fuera de Git y un solo escritor:

```powershell
$SOURCE = 'C:\ruta-privada\original.mov'
$PACKAGE = 'C:\ruta-privada\envio1'
$EXPECTED = (Get-FileHash -Algorithm SHA256 -LiteralPath "$SOURCE").Hash.ToLowerInvariant()
# Cotejar primero con la huella independiente autenticada.
py -3.12 -m tools.private_transfer split "$SOURCE" "$PACKAGE" --expected-sha256 "$EXPECTED"
```

Emisor: cotejar `$EXPECTED` con la huella de la fuente autenticada y
conservarla en el registro privado independiente antes de enviar el paquete.
El SHA-256 de los tres originales se ha recuperado de metadatos de Drive;
no se publica aquí. Transferir el paquete manteniendo los nombres exactos.
Usar una carpeta distinta por original; no mezclar partes. El manifiesto
no contiene el nombre del archivo original, pero sí huellas privadas.

Receptor: recuperar la huella esperada por ese canal independiente, **no**
copiarla del propio manifiesto recibido. Después:

```powershell
py -3.12 -m tools.private_transfer join 'C:\ruta-privada\recibido1' 'C:\ruta-privada\original-recuperado.mov' --expected-sha256 "$EXPECTED"
```

POSIX usa `python3.12` con los mismos argumentos. El original y las partes
se conservan. Se lee con búfer de 1 MiB, se validan inventario, orden, cotas,
tamaños, cada digest y el digest completo antes de publicar la recomposición.
Se rechazan archivos extra o faltantes, enlaces directos, destino ocupado,
fuentes vacías y manifiestos de más de 2 MiB. Máximo 4.096 partes. La
publicación del archivo usa un enlace duro exclusivo: el sistema de archivos
debe soportarlo. Ante fallo manejado se limpia el temporal; tras caída del
proceso puede quedar `.incomplete-transfer-*`, nunca una recomposición verificada.

Las carpetas padre deben ser locales, privadas y de confianza; el programa
no proporciona un sandbox, cifrado, autenticación ni bloqueo entre procesos.
En POSIX el temporal es 0700 y la recomposición 0600; en Windows revisar
los permisos heredados. No ejecutar dos escritores sobre el mismo destino
de fragmentación. Espacio adicional: aproximadamente un original por paquete
y otro durante recomposición. No borrar originales ni duplicar paquetes
ya comprobados. No hay ahorro de almacenamiento acreditado por fragmentar.

Prueba efectuada: archivo **generado** de más de 256 MiB, tres partes bajo
128 MiB, recomposición exacta con huella calculada independientemente al
crear la fuente. También corrupción, truncado, extras/faltantes, inventario,
interrupción y destino ocupado. Esto prueba el transporte local; todavía
no se han transferido los bytes de las tres sesiones reales por esta vía.

## Auditor independiente de segmentos

`sanvic.offline_action_segments.audit_action_segments` recibe objetos Python;
no modifica ni reemplaza los formatos de #288/#290. `OriginalTimeline`
contiene el digest del original, sesión, grupo, partición, **todos** sus PTS
exactos, duración y exposición revisada independientemente. `SegmentMap`
aporta clip, digest de derivado, identidad de origen, primer índice y los
PTS originales/locales. La exposición TEST queda solo con el evaluador;
no exportar este objeto al productor.

Comprueba segmentos contiguos respecto a la agenda completa, igualdad
exacta de PTS y deltas relativos, índices sin solapamiento, clips/derivados
únicos y pertenencia constante a sesión, grupo y partición. Rechaza grupos
o sesiones compartidos entre particiones, una sesión declarada en grupos
distintos incluso dentro de una misma partición y un derivado que suplante otro
original. Se admiten varios originales de una sesión si conservan su grupo y
partición; esto no acredita independencia. La validación de PTS usa pares
adyacentes sin copiar la cola de la tupla. No descubre parentescos no declarados, ni autentica consentimiento,
decodificación, identidad física o continuidad. El llamador contrasta esas
propiedades con el expediente y los bytes reales antes de usarlo.

Conserva por original, incluso si no se selecciona ningún segmento:

| Campo | Qué cuenta |
|---|---|
| `reviewed_ns` | Toda exposición revisada del original, fijada sin predicciones. |
| `within_segment_ns` | Intersección revisada entre primer y último PTS de cada segmento. No equivale a cobertura observada por el modelo. |
| `boundary_ns` | Intersección revisada de las celdas entre segmentos de índices adyacentes. Requiere resolver continuidad y estado causal por separado. |
| `unrepresented_ns` | Resto revisado: huecos de selección, prefijo o cola sin cuadro de cierre. |
| `standalone_unobserved_ns` | `boundary_ns + unrepresented_ns`; tiempo que queda fuera de las ventanas internas al tratar segmentos por separado. |

Invariante exacta: `reviewed_ns = within_segment_ns + boundary_ns + unrepresented_ns`.
EOF y duración no aportan un cuadro de cierre. El auditor no recorta acciones
de referencia a las selecciones ni convierte divisiones de archivo en cortes
físicos. Evaluar las referencias completas del original conserva FN y
denominadores; una acción que cruza una costura no debe desaparecer.

25 pruebas focales, 6.464 combinaciones contra oráculo discreto de conjuntos,
tiempos irregulares y mayores de 2^53. Linux x86_64/Python 3.12.16: agenda
generada de 100.000 cuadros, 391 segmentos de hasta 256 cuadros, 7 repeticiones
del auditor después de preparar las entradas: mediana pared 7,675 ms
(6,969–11,059), CPU 7,677 ms, RSS máximo **del proceso completo** 23.371.776 B.
Conserva 3.333,3 s revisados, incluidos 13 s de costuras; cero tiempo sin
representar en ese ejemplo. Sin inferencia, imágenes ni medida de energía.
O(F + S log S + R) en tiempo y O(S) auxiliar, sin máscaras por fotograma.
No se ha medido una mejora frente a un sistema previo equivalente.

## Revisión compartida necesaria

La propuesta inicial DEC-S-LONG-SESSION r1 se registró en
[#280](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7679879149).
Santiago aporta auditor y transporte; Miguel conserva importador, anotador
y entrenamiento. r2 ya está aceptada bilateralmente; la puerta técnica está cotejada; completar la anotación y custodia
antes de validar un lote de entrenamiento. #290 6794f0c aún limita 256 cuadros por clip,
inicio de derivación ≤4.096 y una selección por original. Para superarlo:

1. Fijar agenda completa y plan de selección antes de predicciones TEST.
   No remuestrear, interpolar PTS ni seleccionar por acciones predichas.
2. Admitir parentesco repetido solo dentro de la misma sesión/grupo/partición,
   con ventanas no solapadas y mapas 1:1 autenticados al original.
3. Conservar exposición y referencias completas, incluidas costuras, desconocidos,
   calentamiento, omisiones y acciones que crucen segmentos. Mantener el estado
   causal por original solo donde el lector y el expediente respalden la
   continuidad; de otro modo, abstenerse y declarar la pérdida, sin borrar tiempo.
4. Santiago sella referencias TEST de manera independiente antes de abrir scores;
   Miguel ajusta solo TRAIN/DEV y sella cabeza/perfil/predicciones antes del cruce.

## Comparación y material histórico

Con las mismas entradas y referencias, usar el evaluador existente para
precisión, recall, F1, FN/omisiones, FP y desconocidos, cobertura, retardos,
FP por hora negativa revisada y exposición fija. Medir pared, CPU y RSS
del ensayo neuronal por separado del replay, con host, configuración y
repeticiones. Comparar geometría/alternativas ligeras solo si aportan el
mismo observable con referencia compatible. Una trayectoria 2D o un error
de ancla no es una predicción de levantar/depositar.

En esta sesión se inspeccionaron dos expedientes históricos de desarrollo
ya recuperables. Describen anclas, trazas y estado temporal de un grupo
exploratorio; no aportan referencias exhaustivas ciegas de las nuevas acciones
ni cotas físicas externas. Reutilizables para diagnóstico y regresión con su
autorización documentada. No reclasificarlos como test independiente ni
entrenar con un test anterior reservado. El inventario visible de la carpeta
de originales devuelve seis vídeos históricos y una demo además de las tres
sesiones nuevas; no acredita localizar los doce históricos completos. Falta
reconciliar el inventario por procedencia sin generar copias innecesarias.

Resultados reales de calidad neuronal todavía no disponibles: no se ha
entrenado nuestra copia, abierto TEST, generado predicciones ni ejecutado
nueva escena. Progreso oficial intacto: 8/25, 32 %, no preparación comercial.

### Transferencia privada Windows (R3, candidatura)

DEC-S-PRIVATE-TRANSFER-WINDOWS r1 y CI nativa aceptadas por Miguel en
`d8fd7046` / `ded58ef7`. No se repiten transferencias ni se usan originales
para validar el cambio: solo archivos generados de hasta 64 KiB.

En Windows `split` requiere `--expected-sha256` obtenido independientemente.
El lector usa un handle nativo NTFS con `FILE_SHARE_READ`: niega nuevos
escritores de datos y borrado/renombrado, y rechaza escritores existentes.
No se supone que ese bloqueo impida cambiar atributos. Mantiene snapshots
estables de camino y descriptor por separado, con ctime dentro de cada vista;
cruza identidad no nula, tamaño, mtime y nacimiento nativo. Reabre el camino
y verifica identidad/atributos antes de publicar, conservando el bloqueo
hasta terminar. Rechaza reparse points (también ancestros), ADS, dispositivos,
UNC y fuentes/destinos sin NTFS verificable. Ante incompatibilidad, falla.

En POSIX se mantienen las cinco comprobaciones originales; el digest externo
en split es opcional, pero si se proporciona se verifica. Join conserva digest
externo obligatorio, inventario estricto, hashes por parte y global, fsync y
publicación por hard-link sin sobrescritura. Una parte se verifica antes de
cerrar su handle; no se mantienen miles de descriptores a la vez. La carpeta
privada sigue requiriendo un único escritor de confianza; no es un protocolo
contra otro escritor del mismo directorio ni un canal de autenticación.

La prueba nativa aislada ejecuta unittest en Windows/Python 3.12 y 3.14,
sin modelos, dependencias extra ni artefactos publicados. No cambiar
protecciones/checks requeridos. El head `9fb9e928` acredita 10/10 pruebas
NTFS en Python 3.12.10 y 10/10 en 3.14.10
([run 49313289070](https://github.com/SantiagoMB7766/Sanvic/actions/runs/49313289070)).
Los eventos PR/push repiten los mismos casos; no son muestras independientes.
La identidad nativa se compara íntegra: volumen de 64 bits y fileID de 128,
sin truncar ni sustituir comprobaciones. La sincronización con main `af655c98`
conserva exactamente los cinco blobs funcionales de lector, pruebas y workflow.
Pendiente cotejo independiente de Miguel sobre el head sincronizado y checks
vigentes antes de integrar. Linux no acredita el comportamiento de Windows.
No repetir el transporte de originales ya verificado.


## Planificación VFR: aritmética exacta (23/12/2026)

Para ticks enteros y escala Fraction, el planificador usa divmod del
numerador por el denominador, con empate al entero par. La condición
de origen par usa el resto módulo dos veces el denominador. Se conserva
la ruta aritmética anterior para otras entradas numéricas. No cambia la
búsqueda de cortes, el límite de inicio 4096, la cota 256 por segmento
ni la contabilidad de prefijo, costuras y cola. Una agenda de 4352 cuadros
sin origen final válido sigue rechazándose.

Contraste aislado de la función extraída del blob base 157fdf81 y
la variante candidata, Linux/Python 3.13.5. 11888/11888 agendas generadas
con informe o error idéntico al anterior; 9 pruebas focales nuevas
(0,14 s), incluidas enumeración independiente de aristas, relojes de
25/26 ticks a 1/600, empates, enteros grandes y límite inviable.
compileall del extracto y pruebas correcto. No checkout integral por DNS;
sin PyAV local. CI integral requerida.

Medianas de 20 pares alternados AB/BA por perfil (ms, solo planificación):

| Agenda generada | Antes | Después |
| --- | ---: | ---: |
| 140, VFR | 0,592 | 0,081 |
| 4352, VFR | 15,885 | 2,409 |
| 4352, reloj disperso admitido | 16,691 | 2,807 |
| 4352, reloj disperso rechazado | 13,478 | 1,329 |
| 4352, reloj entero denso | 14,578 | 2,594 |

La variante inicial de ventana monótona no mejoró de forma relevante
el coste VFR y se descartó. No se mide decodificación, derivación,
entrenamiento, inferencia ni FPS. No se incluyen datos reales.

## Preparación de MP4 a 90 kHz · 01/01/2027

En un original con base 1/90000, el codificador MPEG-4 del derivado
rechazaba el denominador antes de escribir el primer cuadro. Para estos
originales se usa 1/30000 solo dentro del codificador. La pista MP4 conserva
1/90000. Cada desplazamiento desde el primer PTS del segmento debe ser
múltiplo de tres ticks originales. Si algún cuadro necesita redondeo o la
relectura difiere en base, ticks o nanosegundos, se descarta el derivado.
No modificar los originales para forzar su entrada.

El plan conserva las costuras fuera de cobertura. Preparar un segmento
para anotación no lo admite en el perfil visual de archivo a 1/600 y −90°.
