# Equipo y líneas de trabajo

**Estado:** propuesta para aprobación conjunta en [#48](https://github.com/SantiagoMB7766/Sanvic/issues/48). La fase 1 ya está integrada ([PR #47](https://github.com/SantiagoMB7766/Sanvic/pull/47)). Asignar una issue en GitHub no aprueba este reparto ni autoriza a empezar la fase 2. Santiago no se asigna hasta que confirme.

| Persona | Responsabilidad principal propuesta |
|---|---|
| Miguel Moreno (`MiguelMorenoMur`) | Ingeniería e infraestructura: modularización y coordinación arquitectónica; captura, recuperación, RTSP/ONVIF y multicámara; backend, API, alertas revisables, persistencia, frontend, usuarios/permisos, seguridad, monitorización, despliegue y escalabilidad operativa. |
| Santiago (`SantiagoMB7766`) | IA y visión: corpus autorizados y entrenamiento cuando proceda; inferencia, evaluación de YOLOX-S/NanoDet y alternativas, detección, análisis temporal, precisión y falsos positivos, calibración e incertidumbre, optimización y aceleración neuronal. |
| Ambos | Arquitectura y contratos compartidos; primer caso de uso y estrategia comercial; privacidad y cumplimiento; propiedad intelectual; pruebas de integración, revisión y decisiones técnicas críticas. |

El responsable principal coordina alcance y cambios; el secundario revisa compatibilidad y puede tomar una tarea por acuerdo. La [matriz de arquitectura](ARCHITECTURE.md) delimita archivos y puntos de contacto, sin exclusividad sobre código.

## Trabajo paralelo propuesto

| Cuándo | Miguel | Santiago | Punto de integración |
|---|---|---|---|
| Tras aprobar #48 y autorizar fase 2 | [#49](https://github.com/SantiagoMB7766/Sanvic/issues/49): fuentes, recuperación y observabilidad; `sources.py`, `resources.py`, `test_sources.py`. | [#50](https://github.com/SantiagoMB7766/Sanvic/issues/50): preparar corpus y aplicar la auditoría; documentación de corpus, `corpus_audit.py` solo si hay una carencia verificada; datos fuera de Git. | Contratos de frame, reloj y huecos; las dos tareas pueden arrancar en paralelo con fuentes y referencias sintéticas. |
| Después de auditar el corpus | Continuar #49 sin tocar detectores ni evaluadores. | [#51](https://github.com/SantiagoMB7766/Sanvic/issues/51): comparar los dos modelos con protocolo fijo, negativos, iluminación y oclusión. | Manifest de versiones y tiempos comparable; no coordinan cambios de defaults durante el ensayo. |
| Tras autorizar fase 3 | [#53](https://github.com/SantiagoMB7766/Sanvic/issues/53): alertas revisables con eventos sintéticos y pruebas de saturación, sin backend definitivo. | [#52](https://github.com/SantiagoMB7766/Sanvic/issues/52): validar un evento observable tras #51, con calibración o incertidumbre explícita. | Mismo contrato congelado; #53 no espera a #52 para sus pruebas sintéticas. Unir las líneas solo al validar la integración real. |

Después: #54 backend/persistencia → #55 interfaz; #56 piloto espera #49, #52 y #55; #57 escala después del piloto; #58 exige evidencias del piloto y capacidad. El desarrollo de cámaras y la optimización neuronal deben acordar presupuestos, pero pueden medirse por separado. `cli.py`, contratos, configuración, manifiestos de métricas, CI y pruebas transversales requieren coordinación previa. Ver [flujo de desarrollo](DEVELOPMENT_WORKFLOW.md).

## Pendiente de acuerdo

Confirmar responsables y suplentes; aprobar los contratos y la política de compatibilidad; elegir un único evento físico, contexto y criterio de éxito del MVP; fijar protocolo de corpus, permisos de datos, privacidad, derechos de uso y revisión humana; acordar presupuestos operativos, entrada al piloto y titularidad/licencia del software. La propuesta no cambia la protección de `main` ni crea una obligación de usar servicios de pago.
