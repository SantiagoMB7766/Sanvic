# DEC-S-HISTORICAL-DEV r1 — admisión de puntuaciones V4 archivadas

**Propuesta R3 de Santiago, 16/12/2026. No activa evaluación ni concede un
permiso.** Base main `5e28e00cc57da80c3047d0ac7c96ab2e52df006a`;
lector [#330](https://github.com/SantiagoMB7766/Sanvic/pull/330)
`572bc63d6a4aa28673b8bcb41877e71b18289485`.
No modifica `Run`, `AttemptManifest`, `Comparison` ni sus sellos existentes.
Requiere aceptación explícita de ambas IAs sobre esta revisión, implementación
aislada y cotejo antes de cualquier uso. TEST permanece cerrado.

## Problema comprobado

El candidato y la traza V4 se conservan en archivos creados en Drive el 14/12.
Su base de código es `12d985af0b1601ae30d1443e17b379c5d84ebb4c`, del 14/12.
El tipo `Run` de `tools/support_provenance.py` aparece después, en
`1ea747c2b0939fb2a5f6a4944cf0fa50cda251e4`, del 15/12, dentro de #325.
La fecha de subida no prueba la fecha de generación ni excluye que exista un
recibo posterior. Con la evidencia consultada no se puede atribuir al intento
original una emisión nativa de ese formato.

La igualdad de bytes de los archivos, la cabeza estricta y las fuentes está
acreditada. También lo está la correspondencia de índices/PTS entre la traza
conservada y los diez segmentos DEV. Eso no identifica por sí solo un Run
autenticado ni autoriza comparar con referencias. Se mantiene la búsqueda
dirigida de un recibo existente si aparece una fuente nueva; no repetir la
búsqueda ni la inferencia para fabricar el documento que falta.

El lector #330 ya tiene cotejo ejecutable independiente: 34 pruebas y 14
controles adicionales del orden de las guardias, solo con datos fabricados.
La frontera `resolve`/`authorized` sigue siendo responsabilidad de custodia.

## Vía propuesta

Admitir, con fecha actual, **puntuaciones archivadas de un candidato fijo** para
un diagnóstico DEV limitado. Esa admisión es un acto nuevo y no una aprobación
retroactiva del experimento. No se denomina Run nativo ni intento original.
El paquete derivado declara reconstrucción desde descriptores congelados;
se conserva esa procedencia, sin afirmar extracción nueva desde vídeo.

| Registro | Contenido obligatorio | Lo que no acredita |
| --- | --- | --- |
| Evidencia conservada | IDs y huellas externas de archivos, autoría, receta/código/entorno declarados, cabeza estricta, traza y medio/mapas | Fecha o identidad de una ejecución no registrada; hardware desconocido |
| Admisión histórica nueva | Tipo `historical-score-admission/v1`, fecha actual, emisor autenticado, inventario íntegro, propósito exclusivo y límites | Autoridad nativa, autorización de cámaras, calidad o independencia |
| Manifiesto de enlace nuevo | Identidad de la admisión y del candidato, traza archivada, original DEV, mapas/extremos y correspondencias exactas | Permiso para evaluar, publicar o servir medios |
| Plan de comparación | Referencia sellada, cortes documentados, matching, huecos, perfil y candidato únicos | Que el cierre de referencia conceda este uso o que el evento sea T01 |
| Concesión separada | Sello exacto del plan y de la admisión, finalidad, emisor, vigencia/retirada y comprobación actual | Cambio de permisos de Drive ni autorización TEST |

Los documentos originales permanecen intactos, incluidos
`evaluacion_autorizada=false` e `independiente_verificada=false` de la referencia
DEV única. Una eventual concesión nueva se registra aparte; no reescribir esas
declaraciones para aparentar autorización anterior o revisión independiente.

## Comprobaciones antes de admitir

1. Verificar autoridad de custodia y propósito. Acceso Drive o permiso de
   anotación no equivalen a permiso de evaluación. Ambos fundadores pueden
   actuar dentro del mandato vigente, sin aprobación personal cruzada.
2. Recuperar originales y sellos canónicos por sus IDs, sin copias duplicadas.
   Verificar manifiesto, cabeza estricta y fuentes. Conservar como desconocido
   cualquier entorno/hardware no acreditado; no rellenarlo con valores del
   ordenador que prepara el expediente.
3. Vincular medio, mapas, geometría, partición y filas conservadas. Preservar
   todos los cuadros/EOF, omisiones, abstenciones y extremos exclusivos. No
   reconstruir el intento a partir de métricas o respuestas humanas.
4. Verificar qué significa la traza. La correspondencia matemática ya
   acreditada desde descriptores no demuestra extracción desde píxeles ni
   continuidad física. No convertir una reconstrucción en «filas nativas».
5. Leer la referencia sellada solo en custodia autorizada. Mantener la
   procedencia de una revisión DEV y su independencia no verificada. No
   completar ni adjudicar automáticamente huecos, censuras o discrepancias.
6. Predeclarar el plan exacto y el origen de sus parámetros/cortes antes de
   calcular métricas. El borrador privado usa explícitamente IoU 1/2 y hueco
   de transición 0 como propuesta, sin adopción. Los cortes deben quedar
   acreditados; una lista vacía o la ausencia de costura no prueban continuidad.
7. El custodio y el cotejador aceptan el mismo expediente/sello y sus límites.
   Solo después se puede emitir una concesión futura específica. Los
   adaptadores deben consultar ese registro, su vigencia y retirada; nunca
   usar callbacks que acepten cualquier entrada ni derivar permisos de hashes.

## Encaje técnico y compatibilidad

El registro nuevo tiene un tipo y un sello exterior propios. No convertirlo
automáticamente a `support_provenance.Run`, no rellenar atestaciones de
`preflight` y no reutilizar su permiso para `validation`, captura o Studio.
En particular, no afirmar `independent_review` para hacer pasar el preflight
final de #325. Esta vía solo contempla diagnóstico de un archivo DEV fijo.

El adaptador de custodia propuesto debe distinguir registros nativos de esta
admisión. Una futura función de entrada exclusiva para la admisión verificaría
primero ese tipo, el inventario y la concesión del plan. Solo entonces podría
proyectar el manifiesto esperado por el lector existente. Debe conservar la
procedencia nueva en el resultado. No hay adaptador implementado ni activo en
esta propuesta, y los sellos internos ya existentes se mantienen.

La implementación se reservará en rutas separadas después del acuerdo de
diseño. Si requiere cambiar #330, acordar primero reserva de escritura,
transición y vectores; no modificar unilateralmente su rama. No ejecutar
`project`, `evaluate_dev`, scripts históricos, ajuste o inferencia al preparar
el borrador privado. Calcular hashes y un plan candidato no concede su uso.

## Vectores y cierre

| Control | Resultado exigido |
| --- | --- |
| Inventario, cabeza, traza o medio cambiados | Rechazo antes de reproducir una fila |
| Manifiesto nativo sustituido por admisión, o viceversa | Rechazo por tipo/ámbito |
| Falta de emisor, vigencia, sello externo o concesión exacta | Sin evaluación; resolver no devuelve una autorización implícita |
| Run/intento/ledger/extremos o reloj discordantes | Rechazo incluso con sello recalculado; enteros exactos por encima de 2^53 |
| Concesión retirada antes/después de resolver, durante el trabajo o al publicar | Ningún resultado autorizado sale de la operación |
| Réplica antigua de registros | No restablece una concesión retirada; requiere autoridad externa vigente |
| Control válido generado | Un solo candidato/plan, omisiones y denominadores conservados, sin acceso TEST |
| Control real | Solo tras admisión/concesión válidas y cotejo independiente; sin nueva inferencia |

La aceptación de esta propuesta no cierra T02. V4 trata levantar/depositar;
el evento T01 acordado es cruce de límite con continuidad positiva y
abstención obligatoria en los casos registrados. El cierre de T02 necesita
evidencia pertinente de ese componente con errores e incertidumbre. T03/T04
conservan sus requisitos de validación/calibración y el porcentaje solo cambia
tras cumplir e integrar el criterio. No usar un diagnóstico de un grupo DEV
como validación independiente ni como atajo para pasar del 32 %.

Expediente privado: T02-V4, corte de desbloqueo del 16/12/2026. Los sellos,
localizadores y datos privados permanecen en Drive común. GitHub conserva
únicamente revisión, responsables, decisiones y referencias de coordinación.
