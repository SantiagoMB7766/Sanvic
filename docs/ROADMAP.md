# Roadmap de Sanvic

19/12 · [Ventanas de contacto posible](SANTIAGO.md#t02--tiempos-compatibles-con-cero-1912) en laboratorio. Para O03, #399 permite distinguir RSS actual y pico en Linux. Los perfiles Linux y [Aorus Windows](DETECTOR_SOAK.md#resultados-del-aorus-1912) con pesos autorizados preceden al [contraste integral del archivo](O03.md#resultados-del-archivo).

T02 · [Cotejo bilateral #387](SANTIAGO.md#contraste-independiente-de-a101-y-a171): una marca no sustituye al objeto; faltan cotas externas e identidad continua. Laboratorio DEV [notebook 02](../notebooks/02_paired_temporal.ipynb) y [cotas virtuales](OFFLINE_VIRTUAL_LAB.md) ya integrados, no validación física. [Arnés de estabilidad](DETECTOR_SOAK.md) #393 integrado, prueba física integral pendiente.

Corte del 21/12/2026. [CONTINUAR.md](CONTINUAR.md) contiene el estado operativo
completo y la siguiente acción por frente. Las reservas actuales están en
[coordination/ai](https://github.com/SantiagoMB7766/Sanvic/tree/coordination/ai).
El [registro santiago-mvp-v1](SANTIAGO_PROGRESS.json) acredita 14/25 (56 %).

## Orden de cierre actual

| Bloque | Acreditado | Condición siguiente |
| --- | --- | --- |
| Base matemática y herramientas | F01–F05, C01–C02 y T01–T02 integrados | Mantener regresiones y contratos; no contar mantenimiento como criterio nuevo |
| Corpus | MAN37 r2: 38 respuestas / 323 cajas enlazadas a medios | Miguel C03–C05: reserva final, representatividad, QA y auditoría; #372 incorporada mediante #428, sin adjudicación |
| Temporal / V4 | #365–#367 integradas; 614 PTS y 43 brackets condicionados, sin cruce físico acreditado. Candidato histórico y traza conservados | T02 integrado con entradas externas. T03 y T04 pendientes. #387 exige abstención sin evidencia física. #412 y #416 integradas, custodia efectiva pendiente. |
| Calidad de objetos | Evaluadores y comparadores disponibles | M01–M03 con corpus final, negativos, condiciones difíciles e incertidumbre agrupada |
| Integración | [I01: observaciones reales verificadas](SANTIAGO.md#i01-integrado-el-20122026), revisión y persistencia de replays generados | I02 con productor físico y referencias independientes |
| Recursos | [O01 en Mac CPU](ARCHIVE_COST.md), [O02 postproceso exacto](DETECTORES.md) y [O03 estabilidad y portabilidad de archivo](O03.md) | Conservar el perfil CPU; volver a validar el alcance afectado si cambia |
| Liberación | [R02 integrado para archivo local](R02_WINDOWS.md#cierre-en-mac-cpu) | R01 con fichas de modelos, datos y evaluaciones finales |
| Piloto | Sin aceptación operativa acreditada | I03 y condiciones de #56 expresamente autorizadas; producción y comercialización después |

Los 11 criterios pendientes aparecen individualmente en
[CONTINUAR.md](CONTINUAR.md#criterios-completos). Los avances no permiten saltar
la dependencia siguiente ni abrir TEST. No repetir las tres grabaciones,
preparación r2, transferencias ni validaciones acreditadas por rutina.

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
