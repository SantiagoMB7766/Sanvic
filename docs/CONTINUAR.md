# Continuar Sanvic

**2 de enero de 2027 · 14 de 25 criterios integrados (56 %).**
El [registro oficial](SANTIAGO_PROGRESS.json) conserva las evidencias.
[Los 25 criterios](#criterios-completos) separan lo integrado de lo pendiente.
TEST permanece cerrado, V4 congelado y M2 inactivo.

## Siguiente paso

Para I02, [comprobar cada original DEV](OFFLINE_VISUAL_CROSSING_STREAM.md#móvil-horizontal-y-anotación-asistida)
antes de calibrar. Cuando lleguen las tomas, registrar qué se grabó realmente
y sellar las referencias independientes antes de abrir propuestas en Studio.
Comprobar si se puede [medir la separación de la base](CONTACT_TRANSITION_LAB.md#medición-de-separación-en-una-vertical-calibrada)
con referencias de altura y fuga válidas para esa posición. Mantener aparte
las declaraciones de apoyo y las etiquetas de evaluación.
Si la rejilla conserva la resolución original, ensayar la [localización en la captura](OFFLINE_BASE_RIM.md#medición-durante-la-captura-móvil)
con zonas y cotas de error independientes. Registrar los cuadros sin borde
y comprobar que se sigue la misma botella antes de interpretar el resultado.
Aplicar el [contraste por ventanas](CONTACT_TRANSITION_LAB.md#contraste-con-referencias-externas)
a la entrega confirmada, incluida la base oculta. El diagnóstico generado aún no acredita contacto físico.

El [cierre de RETAIL](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-8161215318)
resolvió la discrepancia del fondo en seis copias. Las 18 vistas de esa
familia TRAIN ya se revisaron y exportaron. No repetir la autorización
general, el depósito ni la revisión. Mantener fuera el incidente real y la
toma de tránsito incierta. No reabrir el visor anterior.

1. **Santiago.** El [cotejo de PERSIST29](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-8282744265)
   cubre los permisos visibles y las revisiones de 41 elementos. Quedan la
   vigencia, retirada de derechos y metadatos de versión, papelera y caducidad.
   Mantener aparte la reserva prospectiva de NEURAL6. En seguimiento,
   [contar los cortes y las esperas](OFFLINE_BACKGROUND_GUARD.md#reinicio-explícito-después-de-un-corte).
   No reutilizar identidades entre tramos.
2. **Miguel y revisión humana.** [CIERRE40](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-8166665296)
   conserva 20 positivas completas, 10 ausencias focales, 7 parciales y 3
   posiciones sin resolver en 13 familias expuestas. Santiago está disponible
   para [revisión](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-8288908504).
   Preparar en privado solo casos autorizados y resolubles. Si es revisión
   ciega, comprobar exposición antes de mostrar imágenes o propuestas.
   Documentar por separado adjudicación y asistencia. Conservar los huecos
   cuando falte evidencia, sin contarlos como negativos.
3. **Antes de comparar modelos.** Separar la referencia de las predicciones
   y fijar agenda, parámetros y grupos. Verificar los permisos por copia,
   modelo y operación. Solo con ambos exports y sus recibos se puede ejecutar
   la [evaluación de la entrega](BOTTLE_HANDOFF.md#evaluación-de-la-entrega).
   El depósito no habilita entrenamiento, inferencia ni evaluación.

**Dependencia independiente del lote.** Para C03–C05 hay que acreditar una
reserva prospectiva y referencias representativas. En QA11 las 18 botellas de
validación dependen de una sola imagen. Al remuestrear los cuatro grupos,
81 de 256 extracciones ordenadas quedan sin positivos. Añadir derivados de
TRAIN no corrige esta limitación. Véanse [cobertura](CORPUS_GROUP_SUPPORT.md)
y [cálculo con recuentos públicos](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-8118903074).

## Recorrido de I02

Para los tres originales DEV previstos, comprobar el alcance por copia
y usar el [perfil horizontal](OFFLINE_VISUAL_CROSSING_STREAM.md#móvil-horizontal-y-anotación-asistida)
si el reloj, píxeles y orientación son admisibles. Medir la escena y fijar
semilla y proyección antes de evaluar. Conservar los cuadros sin inferencia
cuando falle el arranque. Contrastar el contacto con referencias independientes
y registrar omisiones, falsos avisos, cobertura y abstenciones. Vincular después
el historial privado y los resultados por sesión a la ficha de desarrollo.
La marca asistida sobre propuestas no resuelve por sí sola CIERRE40.

El host puede [abrir desde Studio una entrega confirmada](OFFLINE_VISUAL_CROSSING_STREAM.md#lectura-directa-del-diario-del-detector).
No activar una cámara ni publicar alertas. La observación visual permanece
en el diario. Los diagnósticos de contacto y región parcial requieren sus
propios permisos y vínculos en memoria. Falta demostrar el recorrido físico
con el candidato real y una referencia independiente.

## Qué se puede reutilizar

| Trabajo integrado | Uso y límite |
| --- | --- |
| [Preparación por PTS](REVIEWED_FRAMES.md) y [vínculo por copia](CORPUS_BINDING.md) | Comprobar el lote existente sin crear particiones nuevas. |
| [Entrega y producción](BOTTLE_HANDOFF.md) y [alcance](BOTTLE_SCOPE.md) | Separar las autorizaciones de anotación, inferencia y evaluación. |
| [Análisis por instancia y grupos](COMPARE_ADMISSIONS.md) | Detectar sustituciones ocultas por los totales y cuantificar réplicas indefinidas. |
| [Studio generado](STUDIO_JOBS.md) | #523 valida el reloj y permite reanudar el prefijo confirmado. I02 sigue pendiente. |
| [Entrega visual real](OFFLINE_VISUAL_CROSSING_STREAM.md#entrega-real-de-observaciones) | I01 integrado. Se conservan 614 PTS y tres entregas verificadas. No se repite inferencia. |

Los borradores #327 y #328 no forman parte de main. I01 ya está cubierto.
Consultar el [cotejo de ambos](https://github.com/SantiagoMB7766/Sanvic/pull/328#issuecomment-8118873391)
antes de recuperar código. No reanudar un experimento antiguo por su posición en el historial.

## Recuperar una sesión sin el chat

Comprobar el remoto antes de actuar:

```bash
git fetch origin
git rev-parse origin/main origin/coordination/ai
```

Fijar literalmente los dos SHA obtenidos. Leer `AGENTS.md` de main y ambos
archivos `READ_BEFORE_WRITE.md` y `READ_AI.md` desde **el mismo SHA** de
`coordination/ai`, por ejemplo `git show SHA:READ_AI.md`. Después revisar
[#280](https://github.com/SantiagoMB7766/Sanvic/issues/280), PR/CI y reservas.
Las copias de main y este corte no sustituyen las memorias vivas.
No considerar vigente una reserva histórica si hay un cierre posterior trazable.

## Criterios completos

La siguiente tabla resume el registro de main. Sus estados, pesos y criterios
no cambian por esta limpieza. Los cierres se acreditan contra el registro y las
condiciones de [T01](SANTIAGO.md#acuerdo-t01--dec-m-event-acceptance-r1-9-de-diciembre-de-2026).

| ID | Criterio | Estado | Siguiente evidencia |
| --- | --- | --- | --- |
| F01 | Adaptadores de los dos exports verificados | Integrado | Evidencia en el registro; conservar regresiones. |
| F02 | Lectores, exportación y evaluación matemática de cajas | Integrado | Evidencia en el registro; conservar regresiones. |
| F03 | Evaluación y comparación incremental por sesión | Integrado | Evidencia en el registro; conservar regresiones. |
| F04 | Cadencia acotada y base matemática temporal | Integrado | Evidencia en el registro; conservar regresiones. |
| F05 | Experimentos sintéticos reproducibles con costes y límites | Integrado | Evidencia en el registro; conservar regresiones. |
| C01 | Protocolo del corpus y controles estructurales probados | Integrado | Evidencia en el registro; conservar regresiones. |
| C02 | Medios autorizados y expediente de procedencia comprobado | Integrado | Evidencia en el registro; conservar regresiones. |
| C03 | Grupos, particiones reservadas y alineación con medios revisados | Pendiente | Miguel · manifiesto final, grupos reservados, exposición/acceso y referencias alineadas. |
| C04 | Anotaciones representativas y control de calidad completados | Pendiente | Miguel · representatividad, control aplicable y discrepancias o incertidumbre documentadas. |
| C05 | Auditoría final aplicada al corpus y cierre de #50 | Pendiente | Miguel · auditoría final cuando C03 y referencias definitivas estén acreditadas. |
| M01 | Comparación de objetos sobre corpus real, mismos frames/admisiones | Pendiente | Comparar candidatos compatibles con mismos frames, admisiones y referencia final. |
| M02 | Negativos y condiciones difíciles con incertidumbre agrupada | Pendiente | Negativos y condiciones difíciles con soporte y análisis por grupos. |
| M03 | Modelo y punto operativo justificados en test reservado | Pendiente | Congelar candidato/punto operativo; autorización TEST separada antes de consultar scores. |
| T01 | Evento, taxonomía y criterios medibles acordados | Integrado | Evidencia en el registro; conservar regresiones. |
| T02 | Componente temporal del evento con errores e incertidumbre | Integrado | Núcleo temporal con entradas externas. Conservar abstención y regresiones. Validación independiente en T03 y T04. |
| T03 | Validación temporal independiente con omisiones y falsos avisos | Pendiente | Referencias independientes y exposición suficiente; contar omisiones, FP y retardo. |
| T04 | Abstención o calibración evaluadas con criterios predeclarados | Pendiente | Evaluar abstención/calibración con protocolo predeclarado y sin ajuste TEST. |
| O01 | Referencia de coste sobre datos/hardware representativos | Integrado | [Archivo Mac CPU, lector y commit](ARCHIVE_COST.md). |
| O02 | Optimización neuronal comparada sin pérdida inaceptable de calidad | Integrado | [Postproceso exacto en Mac, misma cobertura](DETECTORES.md). |
| O03 | Estabilidad prolongada y portabilidad del motor IA validadas | Integrado | [Archivo CPU protegido en M3, Linux y Windows](O03.md#resultados-del-archivo). |
| I01 | Salidas IA y ejemplos conformes al contrato compartido aprobado | Integrado | [#446: entrega visual real](OFFLINE_VISUAL_CROSSING_STREAM.md#entrega-real-de-observaciones) y contraste íntegro; preservar ejemplos y abstenciones. |
| I02 | Contribución IA a integración extremo a extremo comprobada | Pendiente | Recorrido físico completo con evidencia independiente; replay generado no lo sustituye. |
| I03 | Aceptación de IA en piloto autorizado y límites documentados | Pendiente | Piloto expresamente autorizado con límites de uso y aceptación documentados. |
| R01 | Model cards y trazabilidad de modelos/datos/evaluaciones finales | Pendiente | Model cards finales ligadas a datos, versión, evaluación y límites. |
| R02 | Regresiones, actualización, retirada y degradación verificadas | Integrado | [Matriz v3 y primera entrega de archivo en destino](R02_WINDOWS.md#cierre-en-mac-cpu). |

## Custodia y cierre de un lote

Drive común es la ubicación de referencia para originales, cierres, sellos,
fixtures, resultados e instrucciones de reanudación. Accesos comprobados en este
lote: Santiago propietario y Miguel escritor. No pedir aprobación personal
cruzada para tareas autorizadas; mantener finalidad, exposición y controles R3.

Organizar por frente/versión y comprobar copia existente antes de subir.
Conservar originales, autoría y archivos sellados; enlazar las copias canónicas.
Los localizadores y hashes privados permanecen en Drive. En GitHub dejar el
identificador del expediente y una referencia al relevo permitido, no sus datos.

Antes de escribir en una rama o expediente compartido, comprobar reserva.
Al cerrar: SHA exacto, pruebas/resultados/omisiones, referencia al expediente,
bloqueo comprobable, responsable siguiente y reserva liberada. No declarar
terminado un trabajo cuyo único ejemplar útil quede en el entorno temporal.

## Referencias de mantenimiento

Los [procedimientos y mediciones anteriores](https://github.com/SantiagoMB7766/Sanvic/blob/d6818a5a335aee508a8b50a2acece1a718718fb7/docs/CONTINUAR.md)
y el [relevo del 16 de diciembre](https://github.com/SantiagoMB7766/Sanvic/blob/d6818a5a335aee508a8b50a2acece1a718718fb7/docs/SANTIAGO_CHAT_HANDOFF.md)
se conservan como antecedentes. Para reproducir las comprobaciones usar
el [entorno de desarrollo](../README.md#instalación-y-prueba-básica)
y el [protocolo del equipo](DEVELOPMENT_WORKFLOW.md).

## Coste integral en Mac

**O01 integrado.** [Referencia de archivo en Mac](ARCHIVE_COST.md):
YOLOX-S 4,014 FPS, 81,10 % de pared en forward. NanoDet pierde la semilla;
sus 1833 omisiones excluyen promoverlo por FPS. Preservar la referencia
y los controles de R02. [O02 integrado](DETECTORES.md): CPU de postproceso
−38,49 % con 1842 filas idénticas. 4,088 FPS observados tras el cambio,
sin atribuir la variación global a una etapa pequeña.

**O03 integrado.** [Archivo sostenido en el M3](DETECTOR_SOAK.md#archivo-sostenido-en-el-m3):
1888,425 s dentro del flujo, 39 entregas y 7982 inferencias exactas.
En el [contraste Mac, Linux y Windows](DETECTOR_SOAK.md#contraste-en-mac-cpu-del-2012)
coinciden los recuentos, pero no los hashes de salida de YOLOX-S. Ya se
localizó la diferencia en el [forward nativo](O03.md). [Ambos destinos x64](O03.md#dos-campañas-x64)
superaron 1800 s, sin cambios de decisiones en la agenda común. Conservar
los originales y los [límites previos](decisions/O03_PORTABLE.md).
Releer con `tools.o03_audit` sin repetir las campañas.

## Evidencia de ciclo

**20/12 · [Matriz de relevo CPU v3](R02_WINDOWS.md#retirada-terminal-con-trabajo-activo).**
V3 distingue sustitución y retirada terminal con un resultado pendiente.
Conserva el control de v2: dos ONNX reales, generaciones 0–18, seis recibos de inferencia y
tres de entrega, ninguno tardío. El contraste de 32 combinaciones produjo
una única alta válida. Reutilizar este ensayo junto al cotejo de archivo;
`--report` requiere un checkout limpio.
La [verificación por bloques](R02_WINDOWS.md#coste-de-la-verificación-por-bloques)
redujo el pico de asignaciones Python de la relectura de YOLOX-S de
35,86 MB a 0,26 MB. El pico RSS del proceso apenas varió. Reutilizar la
comparación AB/BA; las cifras de Mac no dimensionan el Aorus.

**20/12 · [QA11 individual conciliada](C04_QUALITY.md#referencia-conciliada-ref20).**
Miguel resolvió 89/89 conjuntos. Referencia de 92 cajas sellada y verificada
en Drive. No repetir QA11 ni 002. Para C04 revisar la cobertura por origen,
negativos y condiciones y mantener separadas las alertas externas. Para C03
falta la reserva final por grupos con exposición y acceso acreditados.

[Parentesco y alcance r1](C04_QUALITY.md#alcance-y-soporte-por-origen-r1):
el manifiesto de preparación pasa el cotejo transitivo con los antecedentes
aportados. Reutilizar la selección documental privada y los dos grupos de
soporte negativo COCO 39 de la vista parcial TRAIN. Para congelar hacen falta
condiciones acreditadas, derechos por copia y reserva verificable.

## Retirada con dos diarios

El ensayo POSIX conecta `Fixture.guard` de [#416](https://github.com/SantiagoMB7766/Sanvic/pull/416)
con `CandidateHost` de [#412](https://github.com/SantiagoMB7766/Sanvic/pull/412).
Se usan bases distintas para autoridad y trabajos. Un subproceso recibe un
primer permiso. Antes del segundo, otra conexión confirma en SQLite la
retirada terminal sin actualizar todavía el testigo externo. Se comprueban
denegación del siguiente permiso y del recibo tardío, cese, purga, rechazo
tras reinicio, prohibición de reutilizar el candidato y acceso de la nueva
versión con su propia concesión. [Límites del testigo](decisions/ACCEL_280.md#retirada-fallos-y-límites-de-operación).

```sh
python -m pytest -q tests/test_accel_retirement.py::test_authority_commit_stops_live_jobs_before_witness_ack
```

Son identidades de laboratorio con un trabajador generado. El [ensayo
YOLOX-S](R02_WINDOWS.md#ensayo-local-con-yolox-s) requiere un export legible
y autorizado. Para el MVP de archivo usar el [custodio local](decisions/VISUAL_DELIVERY.md#custodio-del-mvp-local).

## Diagnósticos DEV sin activación

El [diagnóstico de exposición](ACTION_DEV_ONE.md) comprueba tiempos,
huellas disponibles y filas de cinco cuadros. Una fila puede existir sin
que sus cuatro transiciones estén revisadas. El [ensayo de replay](STUDIO_DEV.md)
comprueba la identidad de la evidencia y la retirada del permiso hasta el
commit local de SQLite. Reproducir ambos con los datos fabricados de las
pruebas y el entorno de desarrollo con backend:

```sh
python -m pytest -q tests/test_action_dev_one.py tests/test_studio_dev.py
```

La admisión de una referencia, el permiso de mostrar vídeo o predicción y la
autorización de una evaluación son decisiones distintas. Ninguna de las dos
herramientas emite permisos, activa un lector real ni modifica el productor.
