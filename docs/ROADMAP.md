# Roadmap

## Corte de integración — 11 de diciembre de 2026

Corte comprobado sobre `88929e4` (11 de diciembre). [#222](https://github.com/SantiagoMB7766/Sanvic/pull/222), [#229](https://github.com/SantiagoMB7766/Sanvic/pull/229) y [#228](https://github.com/SantiagoMB7766/Sanvic/pull/228) integradas: restauración de copia, demo local vacía y exclusión de medios privados con extensiones de cualquier caja.

**Prioridad: primera demostración de un cruce físico ([#48](https://github.com/SantiagoMB7766/Sanvic/issues/48)).** [#230](https://github.com/SantiagoMB7766/Sanvic/pull/230) aporta un productor experimental exclusivamente sintético; [revisión independiente de Miguel](https://github.com/SantiagoMB7766/Sanvic/pull/230#issuecomment-7617934791): 134 pruebas focales y 10 sondas propias aprobadas sobre `f2be722`. Sincronizado a `142aed9` con los tres blobs revisados intactos; 12/12 controles vigentes en 142aed9; autorización explícita pendiente. [#231](https://github.com/SantiagoMB7766/Sanvic/pull/231) demuestra geometría generada → adaptador v1 → API local → SQLite → consola: A 201 y revisión, B/C sin alta y D 200 tras reinicio con identidad y revisión conservadas (resultados de Miguel, CI aprobada en `3af7baa` y rerun solicitado por Santiago 10/10 E2E; pendiente resolver equivalencia de cotejo R3 y base/CI/autorización vigentes). Ambas PR son candidatas, no código integrado ni validación física.

La [enmienda experimental r2](https://github.com/SantiagoMB7766/Sanvic/issues/48#issuecomment-7617914905) acepta un tramo autorizado de 33 observaciones consecutivas, con resolución conservadora 43.333.334 ns, hueco máximo 80 ms, ventana de cruce 2 s y margen .08, sin extrapolación. Pendientes: completar referencia independiente de ocupación/contacto y continuidad, ratificar geometría/escala física y medir el productor completo en el host previsto (RSS pico ≤512 MiB y cierre ≤2 s tras retorno nativo). No activar vídeo ni POST físico hasta satisfacer condiciones y cotejo R3. No solicitar repetir las grabaciones existentes por defecto.

**Actualización del bloque físico:** el fundador confirma que la botella permaneció apoyada en el suelo durante todo el desplazamiento. Revisión visual directa de los 33 fotogramas y [#233](https://github.com/SantiagoMB7766/Sanvic/pull/233) (12/12) respaldan la preparación geométrica; [#235](https://github.com/SantiagoMB7766/Sanvic/pull/235) añade replay offline acotado, 14 nuevas pruebas focales y 19 previas, tres pasadas de 33/33 PTS, 32/32 hipótesis adyacentes, bracket de imagen de 416,666666 ms, mediana 4,906 ms por frame entre pasadas, RSS máximo 137,633 MiB y release máximo 0,859 ms en Linux de desarrollo. No evento, POST, referencia física independiente completa ni presupuesto de host objetivo acreditado. Superficie real suelo: ratificar adecuación al perfil previo antes de activar. El apoyo declarado no es una predicción. #235 apilada en #233, pendiente cotejo R3 y controles; no cambiar criterios. Reparto DEC-S-AI-OWNERSHIP r1 aceptado bilateralmente; [#234](https://github.com/SantiagoMB7766/Sanvic/pull/234) laboratorio semántico Miguel independiente, no runtime, actualización normativa futura conjunta.

**8/25 (32 %) sin cambios.** Cerrar primero la demostración acotada; mantener C03–C05, M01–M03, T02–T04, I01/I02 y restantes criterios pendientes conforme al [registro de Santiago](SANTIAGO_PROGRESS.json). No declarar piloto ni cambiar objetivos por una demo.

## Corte de integración — 10 de diciembre de 2026

[#197](https://github.com/SantiagoMB7766/Sanvic/pull/197) incorpora T01 al registro: Santiago está en 8/25 (32 %), con T02 y C03–C05 pendientes. [#200](https://github.com/SantiagoMB7766/Sanvic/pull/200) y [#202](https://github.com/SantiagoMB7766/Sanvic/pull/202) aportan cruce y asociación experimentales offline; las pruebas hasta [#208](https://github.com/SantiagoMB7766/Sanvic/pull/208) no validan eficacia ni continuidad del objeto.

Siguiente bloque propuesto en #48: cotejar el recorrido fixture→adaptador→API→SQLite→revisión con bloqueo de roles y auditoría, conservando ADR 0033/0034. Verificar que huecos, omisiones, abstenciones y errores no producen altas, que los reenvíos conservan identidad y que la limpieza es íntegra. Santiago caracteriza por separado reloj/huecos y cobertura offline; Miguel prepara el recorrido sintético y el presupuesto de historial. Cualquier decisión operativa queda pendiente de acuerdo R3 y cotejo. La campaña [#94](LOCAL_SOAK.md#ensayo-de-24-horas--10-de-diciembre-de-2026) no acredita estabilidad continua; priorizar corrección y regresiones breves.

## Corte de mantenimiento — 9 de diciembre de 2026

Las PR [#161](https://github.com/SantiagoMB7766/Sanvic/pull/161), [#162](https://github.com/SantiagoMB7766/Sanvic/pull/162) y [#163](https://github.com/SantiagoMB7766/Sanvic/pull/163) están integradas (base de código `43d8f7be4459e80036edacbad24fb83c4e02c3da`). Mejoran algoritmos y validación, sin nuevos criterios del MVP de Santiago (7/25, 28%). Prioridades al reanudar: perfil completo de latencia, corpus anotado con particiones independientes, contrato restante y validación física autorizada. Consultar [continuidad](SANTIAGO.md) y coordinación viva; no interpretar el cierre de issues como finalización de fases.

## Plan de ejecución por fases

Las versiones 0.x describen la evolución técnica existente. Las fases de GitHub agrupan entregables y no son números de versión. No hay fechas comprometidas. La fase 1 está completada. La fase 1.5 organiza el reparto y los contratos: el adaptador sintético y el contrato temporal ya se integraron, pero los criterios operativos restantes no están acreditados. Las fases siguientes conservan sus dependencias y no se activan por el mantenimiento o el cierre administrativo.

| Fase / milestone | Entregable y dependencias principales |
|---|---|
| [1 · Estabilización](https://github.com/SantiagoMB7766/Sanvic/milestone/1) | Completada: [#46](https://github.com/SantiagoMB7766/Sanvic/issues/46) y [PR #47](https://github.com/SantiagoMB7766/Sanvic/pull/47), línea 0.1. |
| [1.5 · Organización y arquitectura](https://github.com/SantiagoMB7766/Sanvic/milestone/2) | Documentación inicial integrada en #59, tablero operativo y reparto aprobado. Adaptador sintético y contrato temporal integrados en #141. [#48](https://github.com/SantiagoMB7766/Sanvic/issues/48) está [cerrada administrativamente](https://github.com/SantiagoMB7766/Sanvic/issues/48#issuecomment-7532601918); siguen pendientes los criterios por perfil y el presupuesto del historial. Retomar esos criterios antes de adoptar nuevos contratos o conectar un productor real. |
| [2 · Validación de modelos e infraestructura](https://github.com/SantiagoMB7766/Sanvic/milestone/3) | Recuperación de captura [#49](https://github.com/SantiagoMB7766/Sanvic/issues/49) en paralelo con corpus [#50](https://github.com/SantiagoMB7766/Sanvic/issues/50) → modelos [#51](https://github.com/SantiagoMB7766/Sanvic/issues/51). Completa evidencia 0.2 y prepara 0.4. |
| [3 · Eventos observables y alertas revisables](https://github.com/SantiagoMB7766/Sanvic/milestone/4) | Validación temporal [#52](https://github.com/SantiagoMB7766/Sanvic/issues/52) y alertas sintéticas [#53](https://github.com/SantiagoMB7766/Sanvic/issues/53) en paralelo con contratos aprobados. Corresponde a 0.3 y parte de 0.5. |
| [4 · Backend y persistencia](https://github.com/SantiagoMB7766/Sanvic/milestone/5) | [#54](https://github.com/SantiagoMB7766/Sanvic/issues/54), API, autorización y datos mínimos para revisión, tras #53. |
| [5 · Interfaz gráfica](https://github.com/SantiagoMB7766/Sanvic/milestone/6) | [#55](https://github.com/SantiagoMB7766/Sanvic/issues/55), interfaz de revisión humana, tras #54. |
| [6 · Cámaras IP y despliegue piloto](https://github.com/SantiagoMB7766/Sanvic/milestone/7) | [#56](https://github.com/SantiagoMB7766/Sanvic/issues/56), piloto autorizado de una cámara, tras #49, #52 y #55. Conserva el historial de diseño RTSP/ONVIF de #7 (0.4). |
| [7 · Optimización y escalabilidad](https://github.com/SantiagoMB7766/Sanvic/milestone/8) | [#57](https://github.com/SantiagoMB7766/Sanvic/issues/57), capacidad y saturación del piloto antes de multicámara (0.5). |
| [8 · Preparación comercial](https://github.com/SantiagoMB7766/Sanvic/milestone/9) | [#58](https://github.com/SantiagoMB7766/Sanvic/issues/58), criterios de salida, cumplimiento y operación tras el piloto y las medidas de capacidad. |

El MVP se propone para un solo contexto y evento observable, una cámara y revisión humana; ambos socios deben acordar el caso y las métricas de éxito. Ver [equipo y dependencias](TEAM.md).

## Evolución técnica 0.x
- 0.1: motor local, memoria acotada, pruebas y métricas experimentales.
  - Implementado: episodios de cambio visual y metadatos temporales acotados; no son reconocimiento semántico de acciones.
  - Segunda revisión de errores/recursos completada en REVISION_002.md. La estabilización añade medición de hilos OpenCV, diagnóstico de captura, timestamps de archivo con estimaciones explícitas y lock de desarrollo; ver [decisión 0014](decisions/0014-core-stabilization.md).
- 0.2: comparar modelos ligeros de objetos en escenas controladas y verificar licencias.
  - Parcial: adaptador YOLOX-S local con integridad verificada, presupuesto neuronal y demo sintética. Implementados evaluador por clase, JSONL/alineación/exportación completa e informes incrementales por sesión. Comparador de configuraciones implementado con validación de referencia/partición/umbrales y cobertura. Experimento de cadencia sintética 1/5 FPS completado con datos numéricos. Ráfaga neuronal acotada implementada como opción y ensayada en EXPERIMENTO_005.md. Barrido de fase/duración/fondo y contraste neuronal acotado completados en EXPERIMENTO_007.md. Particiones por grupos y controles/distractores/repeticiones/huecos implementados; compensación opt-in comparada en EXPERIMENTO_008.md, con más CPU ligera y menos admisiones/JPEG. NanoDet FP32 opt-in con contrato/licencia/integridad verificados y comparación aislada completada en EXPERIMENTO_009.md: menor coste y pérdida de detecciones al umbral fijado en el dibujo, sin cambiar YOLOX-S por defecto.
  - La [auditoría de corpus](CORPUS.md) ya valida manifiestos, soporte y cobertura. El [corpus público 001](PUBLIC_CORPUS_001.md) aporta 16 fotografías con procedencia/licencia y verificación de bytes; aún faltan anotaciones, grupos reservados y representatividad. C02 completado con #130 integrada (`266b1f1`); #50–#52 se cerraron administrativamente y sus dependencias técnicas siguen pendientes.
- 0.3: comprensión temporal de eventos físicos, calibración e incertidumbre.
  - Base matemática parcial: evaluador de presencia binaria anotada con cobertura, primera observación y censura de clips/huecos. No clasifica incidentes ni estima incertidumbre real.
  - Regresión escalar experimental con estado constante; la [revisión 019](EXPERIMENTO_019.md) conserva residuos pequeños mediante factores de raíz cuadrada. Pruebas matemáticas, sin calibración real ni cierre de #52. El siguiente entregable principal sigue siendo corpus autorizado y anotaciones independientes (#50), antes de comparar modelos (#51).
- 0.4: RTSP/ONVIF, reconexión, autenticación, aceleración y búfer comprimido.
- 0.5: procesamiento multicámara acotado, coordinación por eventos físicos, revisión humana y evidencias autorizadas.
- Futuro: Linux embebido en hardware compatible, arranque seguro y actualizaciones firmadas.
No confundir investigación con autorización de despliegue. Priorizar pruebas reproducibles, coste bajo y privacidad.

## Pendientes consolidados — 2026-12-06

Las issues y propuestas siguientes se cierran por petición de limpieza del repositorio. El cierre administrativo no significa que el trabajo pendiente esté implementado o validado. Se conserva aquí su seguimiento y el historial de cada enlace.

| Trabajo | Estado real y siguiente paso | Historial |
| --- | --- | --- |
| Seguridad y colaboradores | Parcial. Reglas de main y CI verificadas; falta comprobar 2FA, secret scanning y push protection. Ver SECURITY.md. | [#2](https://github.com/SantiagoMB7766/Sanvic/issues/2) |
| Validación de Windows | Pendiente. Ejecutar pytest y escena sintética en Windows; webcam solo en un espacio autorizado. Registrar versiones y resultados sin imágenes personales. | [#3](https://github.com/SantiagoMB7766/Sanvic/issues/3) |
| Modelo ligero de visión | Parcial. Adaptador YOLOX-S de OpenCV Zoo, archivo verificado, demo STOP y ensayo de recursos implementados. Evaluador de cajas por clase, JSONL/alineación/exportación completa e informes por sesión implementados. Comparador de configuraciones implementado. Experimentos de cadencia, ráfaga y fase/duración/fondo completados. Particiones por grupos, controles y compensación opcional implementados/ensayados. NanoDet y comparación aislada completados en EXPERIMENTO_009.md. Siguiente: auditoría de corpus externo anotado y ampliación representativa consentida; no elegir defaults por el dibujo. Sin identificación personal. | [#5](https://github.com/SantiagoMB7766/Sanvic/issues/5), [#20](https://github.com/SantiagoMB7766/Sanvic/issues/20) |
| RTSP/ONVIF | Pendiente. Evaluar compatibilidad, límites de tiempo, reconexión y protección de credenciales, sin publicar URL privadas. | [#7](https://github.com/SantiagoMB7766/Sanvic/issues/7) |
| Actualización de Actions | Completada mediante PR #28 y #29: checkout 7.0.1 y setup-python 7.1.0, fijadas por SHA, con revisión de compatibilidad y CI conjunto. Se conservan permisos y checks. | [#9](https://github.com/SantiagoMB7766/Sanvic/pull/9), [#10](https://github.com/SantiagoMB7766/Sanvic/pull/10), [#28](https://github.com/SantiagoMB7766/Sanvic/pull/28), [#29](https://github.com/SantiagoMB7766/Sanvic/pull/29) |
| OpenCV 5 | Pendiente de validar. Mantener el límite actual de OpenCV 4 hasta comprobar formatos, plataformas, rendimiento y licencias; las propuestas se cierran sin fusionar. | [#11](https://github.com/SantiagoMB7766/Sanvic/pull/11) |

La evaluación temporal de [#6](https://github.com/SantiagoMB7766/Sanvic/issues/6) sí está implementada mediante [PR #8](https://github.com/SantiagoMB7766/Sanvic/pull/8): emparejamiento de cardinalidad máxima y pruebas de intervalos solapados. No implica validación semántica de incidentes.

Consultar el historial enlazado y el protocolo de colaboración antes de retomar una tarea. No se desactivan Dependabot ni los controles de seguridad.
