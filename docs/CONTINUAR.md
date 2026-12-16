# Continuar Sanvic

Corte del 16/12/2026. Fuente de progreso: `santiago-mvp-v1` en main
`5e28e00cc57da80c3047d0ac7c96ab2e52df006a`. **8/25 criterios integrados (32 %)**,
0 puntos preparados y 68 puntos pendientes. Cada criterio pesa cuatro puntos.
El porcentaje no mide precisión, esfuerzo ni preparación comercial.

## Recuperar una sesión sin el chat

Representar a Santiago y consultar el remoto antes de actuar:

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

## Lo que ya se conserva

- F01–F05, C01–C02 y T01 están integrados. Núcleo local, evaluadores y contratos
  matemáticos disponibles; el [registro](SANTIAGO_PROGRESS.json) enlaza la evidencia.
- Tres tomas independientes y su preparación r2 ya acreditadas. No repetir
  grabaciones, transferencia, extracción o entrenamiento para suplir documentos.
- #285 y las correcciones de reloj/padding/NTFS están integradas. Los replays
  generados acreditan su recorrido, no reconocimiento físico real.
- MAN37 r2 acredita 38 respuestas y 323 cajas de Y16 B ligadas a sus imágenes.
  B sirve para DEV; autocontrol y revisión asistida se conservan aparte.
- V4 conserva cabeza estricta, código, receta, descriptores y traza histórica.
  Su identidad e integridad pueden cotejarse sin ejecutar scripts históricos.

## Frentes al corte

| Frente | Estado y evidencia | Siguiente acción verificable |
| --- | --- | --- |
| C03–C05 / MAN37 | Miguel mantiene MAN37-G; [r2](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7768257550) cierra el enlace B | Selección/reserva final por grupos, QA y auditoría; no reabrir B ni autocontrol |
| T02 / V4 | [#330](https://github.com/SantiagoMB7766/Sanvic/pull/330) `572bc63d`, borrador R3. Cotejo de archivos/PTS preparado, sin evaluación | Acreditar los registros separados descritos abajo y ejecutar solo el cotejo autorizado |
| Studio | [#340](https://github.com/SantiagoMB7766/Sanvic/pull/340) `2f94a883`, cotejo independiente 1/1, cero omitidas (6,2 s de caso; 9,0 s total) | JPEG del cuadro 75 contra AVI y misma fila/revisión tras reinicio/reentrega acreditados; verificar composición/CI antes de integrar |
| Admisión DEV | [#343](https://github.com/SantiagoMB7766/Sanvic/pull/343) `d087deb6`, borrador R3 | Cotejo SQLite/retirada y adaptador de custodia real; no activar por el pase generado |
| Exposición DEV | [#329](https://github.com/SantiagoMB7766/Sanvic/pull/329) `09e1df69`, borrador; conformidad focal previa | Comprobar delta, composición y CI actuales; sin nueva inferencia |
| Entrega/retirada | [#325](https://github.com/SantiagoMB7766/Sanvic/pull/325) `a917713f`, borrador R3 | Cotejar pérdida de permiso, IPC y purga; candidato/autoridad/host finales después |
| Otros laboratorios | [#327](https://github.com/SantiagoMB7766/Sanvic/pull/327) y [#328](https://github.com/SantiagoMB7766/Sanvic/pull/328), borradores | Reloj I01 y mesa progresiva; no confundir con integración ni promover automáticamente |
| Aorus / O01 | [validaciones anteriores](AORUS_PHYSICAL_VALIDATION.md) reutilizables | Proveedor físico y escena acordados, luego medición integral; no repetir preflight |

Los SHA de esta tabla son un corte, no una instrucción para ejecutar un HEAD
antiguo. Confirmar los actuales por GitHub antes de reservar o publicar.

## T02: vínculo y permiso son comprobaciones separadas

El expediente privado contiene el comando `verify_t02.py` y el cotejo
`T02_cotejo_20261216_r1.json`. Verifica hashes, cabeza/fuentes conservadas,
mapas del medio y correspondencia de la traza, sin inferencia ni evaluación.
El recibo de transferencia DEV declara expresamente que no concede evaluación.

Falta acreditar en la custodia consultada:

1. Recibo autenticado del **Run**, ligado al medio, candidato, receta,
   extractor, código y entorno exactos.
2. Manifiesto del **intento histórico**: `original_sha256`, `run`, `attempt`,
   `ledger` y `ends_ns`, ligado a las filas conservadas. `resolve(Comparison.seal)`
   debe devolver ese registro desde custodia, no reconstruirlo del resultado.
3. Concesión vigente del sello exacto de **Comparison**, con referencia,
   cortes y parámetros fijados. Acceso Drive, anotación y Studio no conceden
   este uso. `authorized` debe consultar la autoridad real, nunca devolver
   `True` incondicionalmente.

No atribuir Run/intento ni permiso a una igualdad de hashes. No convertir la
traza conservada a otro ledger para fingir procedencia. Reanudar primero el
verificador privado con rutas nuevas de salida; el recibo de reanudación enumera
los documentos pendientes. La evaluación requiere además referencias y
compatibilidad acreditadas. TEST permanece cerrado.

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
| T02 | Componente temporal del evento con errores e incertidumbre | Pendiente | Santiago · vínculo histórico V4/Run/intento/traza y concesión Comparison, luego cotejo autorizado. |
| T03 | Validación temporal independiente con omisiones y falsos avisos | Pendiente | Referencias independientes y exposición suficiente; contar omisiones, FP y retardo. |
| T04 | Abstención o calibración evaluadas con criterios predeclarados | Pendiente | Evaluar abstención/calibración con protocolo predeclarado y sin ajuste TEST. |
| O01 | Referencia de coste sobre datos/hardware representativos | Pendiente | Medición integral representativa en Aorus Windows, incluido proveedor y cierre. |
| O02 | Optimización neuronal comparada sin pérdida inaceptable de calidad | Pendiente | Comparación reproducible en igual entrada/host; calidad y coste antes/después. |
| O03 | Estabilidad prolongada y portabilidad del motor IA validadas | Pendiente | Estabilidad y portabilidad del motor completo; pruebas nativas donde corresponda. |
| I01 | Salidas IA y ejemplos conformes al contrato compartido aprobado | Pendiente | Vincular salida real admisible, contrato, entrega y revisión de la misma versión. |
| I02 | Contribución IA a integración extremo a extremo comprobada | Pendiente | Recorrido físico completo con evidencia independiente; replay generado no lo sustituye. |
| I03 | Aceptación de IA en piloto autorizado y límites documentados | Pendiente | Piloto expresamente autorizado con límites de uso y aceptación documentados. |
| R01 | Model cards y trazabilidad de modelos/datos/evaluaciones finales | Pendiente | Model cards finales ligadas a datos, versión, evaluación y límites. |
| R02 | Regresiones, actualización, retirada y degradación verificadas | Pendiente | Cotejo independiente de actualización/retirada/degradación; matriz en candidato/host finales. |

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

## Mantenimiento y límites

El lote revisa estructuralmente los 710 archivos y 226 Markdown del árbol base;
no equivale a certificar semánticamente cada línea de todos los experimentos.
No se encontraron copias exactas ni dependencias generadas versionadas en ese
inventario. Tras la limpieza, 227 Markdown y 344 destinos relativos fuera de
bloques de código, sin archivos de destino ausentes. No se verifican URLs
externas ni todas las anclas. Se compactan las entradas de continuidad y se conservan los cortes
anteriores mediante enlaces permanentes de Git. No borrar contratos, pruebas o
evidencias porque tengan fecha antigua.

Las mediciones matemáticas/de recursos conservan su dominio: tiempos enteros,
soporte por grupos, omisiones y desconocidos. No afirmar mejora de CPU/RSS,
energía o calidad sin comparar la misma entrada y host con un protocolo fijo.
