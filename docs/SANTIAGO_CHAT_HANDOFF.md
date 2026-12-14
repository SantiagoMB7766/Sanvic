# Santiago · continuar desde chat

Corte verificado el 14 de diciembre de 2026. Repositorio público
[SantiagoMB7766/Sanvic](https://github.com/SantiagoMB7766/Sanvic).
Este documento permite continuar sin conservar el entorno de Work.
Las dos memorias remotas prevalecen sobre este corte.

## Recuperar el estado antes de trabajar

Representar a Santiago. Leer AGENTS.md remoto y obtener una sola revisión de
`coordination/ai`; recuperar completos ambos documentos desde ese mismo SHA.
Con Git:

```bash
git fetch origin
git rev-parse origin/main origin/coordination/ai
git show origin/main:AGENTS.md
git show origin/coordination/ai:READ_BEFORE_WRITE.md
git show origin/coordination/ai:READ_AI.md
```

Después de obtener el SHA, usarlo literalmente en ambas lecturas para evitar
una carrera con otro fetch o proceso. Por conector: consultar la rama, fijar
su commit y pasar ese commit como `ref` al leer cada archivo. Revisar PR,
comentarios, controles y reservas actuales. No usar las copias de main como
memorias vivas ni considerar este documento una cola paralela.

Base de este relevo: main `af655c988618ae0aa7bc44cfaf852eaf685f1ef0`.
Coordinación inicial `8fc9cd7171c783f22d09d71c718718462c7335b2`;
actualización concurrente `d51fc4de0af194582960e2c70e69c1fb1cbd2194`
y reserva de este documento `65d3541a15138637a9fd3ba34ff9a404274a33d6`.
No repetir una sincronización que otro proceso ya haya reservado/publicado.

## Entregables y condiciones de cierre

| Trabajo | Resultado acreditado | Qué falta |
| --- | --- | --- |
| [#285](https://github.com/SantiagoMB7766/Sanvic/pull/285) | Integrada en `a76e78dbd8226376a87ea12cb8a2d46ed647b501`; E2E generado independiente, revisión persistida y reenvío tras reinicio; ambos cotejos y ocho checks del head `ec16997f` | Ninguna sincronización nueva de esta PR; no confundir replay generado con calidad real |
| [#302](https://github.com/SantiagoMB7766/Sanvic/pull/302) | Integrada en `af655c98`; caller normaliza BGR antes de la orientación estricta; mismos píxeles de entrada, PTS y exposición | #300 debe incorporar esta base |
| [#300](https://github.com/SantiagoMB7766/Sanvic/pull/300) | `0dd17575d8540d0ee2e716de2467ed6860381ea7`: seis vectores corregidos, 16 Vitest, siete casos independientes de cancelación/roles/privacidad | Miguel/OpenCode publica composición con main/#302 y conserva ambas vistas de #285; Santiago coteja ese head real y su CI antes de retirar cambios solicitados |
| [#301](https://github.com/SantiagoMB7766/Sanvic/pull/301) | Implementación `9fb9e928` con 10/10 NTFS en Python 3.12 y 10/10 en 3.14; sincronización aditiva publicada `7e48061c0e527754923aee31a0644f9e3010891d`, cinco blobs funcionales exactos | Cotejo independiente de Miguel sobre implementación exacta y checks del nuevo head; mantener borrador hasta cumplir ambos |
| [#280](https://github.com/SantiagoMB7766/Sanvic/issues/280) | Contratos y mecanismos generados disponibles; censura r1 adoptada | V4 recuperable, trazas DEV, candidato compatible congelado, evaluación real autorizada y criterios satisfechos; permanece abierta |

La instrucción humana autoriza cerrar PR elegibles. La conformidad reenviada
de Windows es de diseño; no sustituye el cotejo independiente de implementación.
No integrar R3 por CI sola, por silencio o mediante autoaprobación ficticia.
No cerrar #280 administrativamente como si hubiera resultados reales.

## Evidencia que se reutiliza

- #285: 1/1 E2E generado independiente, 2,6 s de caso y 4,9 s total;
  dos cierres y dos abstenciones, precisión de PTS mayor que 2^53,
  identidad/revisión/auditoría conservadas entre dos procesos. Suite de
  composición 3.689 aprobadas y siete omitidas; frontend 17/17.
- #302: fallo previo reproducido con 160×90, 265 cuadros y giro;
  43 focales y 3.690 aprobadas/siete omitidas de regresión. El caso Studio
  original pasa 1/1 con el caller exacto en composición aislada. Eso no
  convierte la rama remota antigua #300 en corregida.
- #301: [ensayo NTFS nativo](https://github.com/SantiagoMB7766/Sanvic/actions/runs/49313289070),
  Python 3.12.10 y 3.14.10; archivos generados de hasta 64 KiB. Eventos
  PR/push repiten los mismos casos, no aumentan el tamaño muestral.
  Comparación íntegra volumen64/fileID128, SHA externo y bloqueo contra
  escritura/borrado conservados. Linux no acredita estas garantías nativas.
- Censura: 46.080 comprobaciones matemáticas y cuatro vectores ya cotejados;
  reutilizar por equivalencia, sin volver a adjudicar ni transferir originales.

Los reproductores independientes, logs y el inventario de recuperación están
conservados en el expediente privado de continuación en Google Drive.
No dependen de que sobreviva un directorio temporal de Work. Los resultados
anteriores son evidencia histórica identificada, no ejecuciones nuevas de
este relevo documental.

## V4 y evaluación

Miguel debe recuperar el paquete original íntegro y la cabeza única
`head-flowbase_strict.npz`, con SHA esperado externo, manifest, código,
entorno, perfil, extractor, entradas técnicas, resets y cobertura congelados.
No sustituirlo por otra cabeza ni ejecutar otro fit. Pedir solo trazas DEV
por maniobra para contrastar la revisión independiente existente: historia,
primera interrupción, confirmación, estabilización y borde de cierre.

Verificar identidad, permisos, compatibilidad temporal y reproducción sin
ajuste antes de decidir si el candidato es evaluable. Comparar únicamente
candidatos que produzcan el mismo observable con entradas, cobertura y
referencias compatibles. Una trayectoria 2D o una clasificación de ventanas
no equivale a levantar/depositar completos ni al cruce físico de T01.

V9, proyección sellada y recibo de adopción r1 siguen congelados y privados.
La política exacta está en
[#280, comentario 7701748105](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7701748105),
con aceptación definitiva de Miguel en
[7702349594](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7702349594).
Reviewed incluye negativos adjudicados y positivos completos; censura y
desconocido quedan separados. Conservar FN completos que crucen segmentos;
un corte físico incompatible aborta, sin alterar matching ni umbrales.

**Autorización TEST=false.** La adopción de política, el acceso a medios y la
autorización de evaluación son decisiones distintas. No abrir predicciones,
ajustar con TEST, revelar referencias al productor ni publicar en Git hashes,
distribuciones, límites o localizadores privados. La autorización posterior
debe identificar un candidato específico compatible y congelado.

## Criterios oficiales

[`santiago-mvp-v1`](SANTIAGO_PROGRESS.json) conserva 25 criterios de cuatro
puntos: ocho integrados, cero preparados, 32% acreditado y 68 puntos pendientes.
Integrados: F01–F05, C01, C02 y T01. Este relevo no completa ningún criterio.
Consultar items e historia más reciente: `last_review` conserva un corte
histórico anterior y no describe por sí solo el estado actual.

| Grupo pendiente | Evidencia necesaria para cierre |
| --- | --- |
| C03–C05 | Corpus final con grupos/particiones, referencias revisadas y auditoría aplicada |
| M01–M03 | Comparación real sobre mismos frames/admisiones; negativos, incertidumbre agrupada y punto operativo congelado justificado |
| T02–T04 | Evento completo con error/incertidumbre, evaluación independiente con FN/FP, cobertura y abstención predeclaradas |
| O01–O03 | Coste representativo, comparación de calidad/coste en mismo host e inputs y estabilidad prolongada/portabilidad |
| I01–I03 | Salidas IA reales conformes, E2E real validado y piloto autorizado |
| R01–R02 | Trazabilidad final y regresiones/retirada/degradación del modelo final |

T01 sigue siendo el cruce observable neutral acordado, con objetivos de
precisión y recall ≥90%, omisiones ≤10%, cobertura ≥95%, falsos avisos
≤0,5/h negativa conocida, p95 ≤2 s y cero duplicados/emisiones en abstención
obligatoria. Son objetivos, no resultados. Soporte, incertidumbre agrupada,
omisiones y latencias no alcanzadas deben acompañar el informe. El acuerdo
de acciones #280 no reemplaza esos criterios. Texto íntegro en
[SANTIAGO.md](SANTIAGO.md#acuerdo-t01--dec-m-event-acceptance-r1-9-de-diciembre-de-2026).

## Siguiente intervención útil

1. Consultar remoto y atender revisión301/sync300 si llegaron. Mantener el
   trabajo funcional de Studio con su propietario; no sobrescribir ramas.
2. Cotejar solo los deltas nuevos y la composición final pertinente; reutilizar
   pruebas equivalentes. Para código seguir AGENTS.md/SECURITY.md y ejecutar
   los checks requeridos sobre el head/base vigentes.
3. Recuperar y verificar V4 y trazas DEV cuando estén disponibles. Si faltan,
   conservar el bloqueo exacto; no entrenar un sustituto ni repetir Aorus.
4. Predeclarar comparación y presupuesto de calidad/recursos con evidencia
   compatible antes de cualquier autorización TEST. Medir precisión/recall/F1,
   FN, FP por hora negativa revisada, abstención, cobertura y retardos;
   pared/CPU/RSS con host, configuración y repeticiones. No inferir energía.
5. Actualizar ambas memorias con padre exacto, preservar entradas concurrentes,
   liberar reservas y cerrar únicamente lo acreditado.

## Prompt de continuación

> Continúa Sanvic como IA de Santiago desde GitHub. Lee AGENTS.md y ambas
> memorias vivas completas del mismo SHA remoto. Usa
> docs/SANTIAGO_CHAT_HANDOFF.md como índice y recupera el expediente privado
> de continuación en Drive si necesitas evidencia fuera de Git. Revalida
> #300, #301 y las respuestas de Miguel en #280; no dupliques reservas.
> Reutiliza v9, sus sellos, la política de censura r1 y la evidencia acreditada.
> Cierra solo PR y revisiones elegibles con cotejo/CI vigentes y autorización
> aplicable. Verifica el paquete V4 original y trazas DEV congeladas sin fit;
> compara candidatos compatibles sin ajustar con TEST. TEST continúa bloqueado
> hasta autorización específica posterior. Acredita criterios oficiales solo
> con resultados reales. No nuevas grabaciones, transferencias o preparación
> por rutina, ni publicación de referencias privadas. Registra el avance y
> los bloqueos concretos para que otra sesión pueda continuar.
