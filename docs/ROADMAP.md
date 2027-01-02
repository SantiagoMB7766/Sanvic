# Roadmap de Sanvic

**02/01/2027 · 14/25 criterios integrados (56 %).** El
[registro oficial](SANTIAGO_PROGRESS.json) fija el estado de cada criterio.
Consultar el [siguiente paso](CONTINUAR.md#siguiente-paso) y las
[reservas vigentes](https://github.com/SantiagoMB7766/Sanvic/tree/coordination/ai)
antes de iniciar trabajo. La revisión individual de TRAIN ya se cerró.
Quedan diez posiciones de cobertura incompleta o incierta en CIERRE40 y
falta acreditar una reserva independiente para validar los modelos.

## Orden de cierre actual

| Bloque | Acreditado | Condición siguiente |
| --- | --- | --- |
| Base matemática y herramientas | F01–F05, C01–C02 y T01–T02 integrados | Mantener regresiones y contratos; no contar mantenimiento como criterio nuevo |
| Corpus | MAN37 r2: 38 respuestas / 323 cajas enlazadas a medios | Miguel C03–C05: reserva final, representatividad, QA y auditoría; #372 incorporada mediante #428, sin adjudicación |
| Temporal / V4 | #365–#367 integradas; 614 PTS y 43 brackets condicionados, sin cruce físico acreditado. Candidato histórico y traza conservados | T02 integrado con entradas externas. T03 y T04 pendientes. #387 exige abstención sin evidencia física. #412 y #416 integradas, custodia efectiva pendiente. |
| Calidad de objetos | [Evaluación pareada y diagnóstico por instancia y grupo](BOTTLE_HANDOFF.md#evaluación-de-la-entrega) | M01–M03 con corpus final, negativos, condiciones difíciles e incertidumbre agrupada |
| Integración | [I01: observaciones reales verificadas](SANTIAGO.md#i01-integrado-el-20122026), revisión y persistencia de replays generados y [cobertura móvil](OFFLINE_VISUAL_CROSSING_STREAM.md#móvil-horizontal-y-anotación-asistida) | I02 con productor físico y referencias independientes |
| Recursos | [O01 en Mac CPU](ARCHIVE_COST.md), [O02 postproceso exacto](DETECTORES.md) y [O03 estabilidad y portabilidad de archivo](O03.md) | Conservar el perfil CPU; volver a validar el alcance afectado si cambia |
| Liberación | [R02 integrado para archivo local](R02_WINDOWS.md#cierre-en-mac-cpu) | R01 con fichas de modelos, datos y evaluaciones finales |
| Piloto | Sin aceptación operativa acreditada | I03 y condiciones de #56 expresamente autorizadas; producción y comercialización después |

Los 11 criterios pendientes aparecen individualmente en
[CONTINUAR.md](CONTINUAR.md#criterios-completos). Los avances no permiten saltar
la dependencia siguiente ni abrir TEST. No repetir las tres grabaciones,
preparación r2, transferencias ni validaciones acreditadas por rutina.

## Condiciones para pasar de ensayo a piloto

| Fase | Comprobación antes de avanzar |
| --- | --- |
| Mesa controlada (DEV) | Admitir por copia los tres originales previstos de levantamiento, deslizamiento y oclusión. Medir botella y escala, verificar orientación, reloj, intervalos de contacto y visibilidad. El deslizamiento con apoyo no debe disparar un levantamiento. Registrar abstenciones con oclusión. |
| Archivo de supermercado | Usar solo copias y operaciones habilitadas. Cotejar decisión, retardo, omisiones y falsos avisos por hora evaluable contra referencias cerradas. Verificar identidad de modelo y entrega, lectura en Studio y registro de revisión. TRAIN expuesto no acredita generalización. |
| Cámara controlada | Con autorización específica, probar la fuente IP y RTSP/ONVIF según corresponda. Forzar desconexión, comprobar reconexión sin unir pistas, latencia, disponibilidad, CPU, memoria, credenciales, borrado y recuperación. |
| Establecimiento | Reabrir [#56](https://github.com/SantiagoMB7766/Sanvic/issues/56) antes del piloto. Exigir autorización específica, validación independiente, límites acordados antes de operar, supervisión humana y retirada comprobada. Detener ante retirada de permiso, pérdida de integridad, fallo de supervisión o límites excedidos. |

No hay piloto autorizado. La demo y los resultados de desarrollo no sustituyen estas comprobaciones.

## Plan por fases

| Fase | Entregable | Dependencias |
| --- | --- | --- |
| Núcleo local | Motor, fuentes, JPEG/colas acotados, objetos y evaluación | Implementado con límites documentados; mantener compatibilidad |
| Evento acotado | Un contexto, un evento observable, una cámara, revisión humana | T01 y T02 integrados. Validar T03–T04 e integración física sin atribuir conducta |
| Calidad y coste | Comparación de candidatos congelados con protocolo fijo | Corpus y referencias finales; autorización específica por finalidad |
| Operación local | Recuperación, retirada, seguridad y rendimiento en destino | Cotejos R3, hardware y controles efectivos |
| Piloto | Aceptación y seguimiento de fallos bajo condiciones acordadas | #49, #52 y #55, además de autorización y privacidad aplicables |
| Capacidad | Saturación, reconexión, RTSP/ONVIF y cámaras adicionales | Piloto y #57; no extrapolar FPS de dibujos a multicámara |
| Preparación comercial | Evidencia y límites de uso, propiedad/licencias y soporte | #58 y criterios previos; no autorización por cierre administrativo |

## Investigación posterior

El motor admite modelos locales explícitos y no descarga pesos durante la
operación. YOLOX-S conserva el valor por defecto; NanoDet y DINOv2 tienen sus
propios contratos y ámbitos experimentales. No cambiar defaults por un ensayo
sintético ni por selección exploratoria en DEV.

La comprensión de secuencias físicas, incertidumbre/calibración, compatibilidad
RTSP/ONVIF, multicámara y Linux embebido se amplían al acreditar sus dependencias.
No implementar identificación biométrica, riesgo individual por rasgos personales,
seguimiento generalizado entre cámaras ni sanciones automáticas.

## Historial y pendientes administrativos

El [roadmap anterior](https://github.com/SantiagoMB7766/Sanvic/blob/5e28e00cc57da80c3047d0ac7c96ab2e52df006a/docs/ROADMAP.md)
conserva cortes, milestones e issues iniciales. Un cierre administrativo de
#48, #50–#52, #56–#58, #93 o #103 no acredita el criterio técnico asociado.
Antes de retomar el asunto, comprobar su estado y condiciones en la issue.
[SECURITY.md](../SECURITY.md) distingue controles comprobados y pendientes.
