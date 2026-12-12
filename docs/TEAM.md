# Equipo y líneas de trabajo

**Estado:** reparto aprobado conjuntamente por Miguel y Santiago, registrado en [#48](https://github.com/SantiagoMB7766/Sanvic/issues/48). La fase 1 se integró en [#47](https://github.com/SantiagoMB7766/Sanvic/pull/47) y la documentación inicial de fase 1.5 en [#59](https://github.com/SantiagoMB7766/Sanvic/pull/59). El acuerdo de responsabilidades no aprueba los contratos v1 ni levanta las dependencias de las issues.

| Persona | Responsabilidad principal acordada |
|---|---|
| Miguel Moreno (`MiguelMorenoMur`) | Infraestructura, captura, recuperación, backend, consola, persistencia, seguridad y operación. En laboratorio dirige adquisición autorizada, licencias, inventario, vocabulario, aprendizaje de categorías, extractores, clasificadores y entrenamiento de YOLOX y DINOv2. |
| Santiago (`SantiagoMB7766`) | Geometría, contornos, evaluación espacial independiente, asociación, seguimiento y continuidad. Matemáticas, estadística, incertidumbre, calibración, análisis temporal, reconocimiento de acontecimientos físicos observables y productor #48. Conserva evaluación de calidad y coste de inferencia. |
| Ambos | Arquitectura y contratos compartidos; primer caso de uso y estrategia comercial; privacidad y cumplimiento; propiedad intelectual; pruebas de integración, revisión y decisiones técnicas críticas. |

El responsable principal coordina alcance y cambios; el secundario revisa compatibilidad y puede tomar una tarea por acuerdo. La [matriz de arquitectura](ARCHITECTURE.md) delimita archivos y puntos de contacto, sin exclusividad sobre código.

## Reparto vigente desde el 12 de diciembre de 2026

[DEC-M-DETECTOR-TRAINING r2](https://github.com/SantiagoMB7766/Sanvic/commit/a70a1373fd69989a6f831dbebafc56561f97457b) sustituye la propuesta r1. Miguel puede ensayar YOLOX multiclase y propuestas genéricas en laboratorio aislado. Santiago compara localización a igual presupuesto, sin volver a entrenar ni adquirir material. Se conservan las bases COCO y Bottle. El test y las reservas permanecen sellados. Usar material autorizado, grupos separados y referencias revisadas. Las anotaciones parciales y regiones ignoradas limitan la adjudicación de falsos positivos.

Siguen siendo R3 el contrato Detection, los adaptadores, el vocabulario compartido, los cambios observables de preprocesado y posprocesado, los pesos y ajustes operativos, la arquitectura, la privacidad, la integración y los criterios de aceptación. Requieren acuerdo bilateral y cotejo independiente. Este reparto no autoriza promoción de modelos, transferencias, gastos ni nuevas escenas.

## Plan inicial de trabajo paralelo (histórico)

Las asignaciones de datos y entrenamiento de este plan quedan sustituidas por r2.

| Cuándo | Miguel | Santiago | Punto de integración |
|---|---|---|---|
| Fase 2 | [#49](https://github.com/SantiagoMB7766/Sanvic/issues/49): captura supervisada integrada. | [#50](https://github.com/SantiagoMB7766/Sanvic/issues/50): preparar corpus y aplicar la auditoría; datos fuera de Git. | Contratos de frame, reloj y huecos; #49 se resolvió sin esperar a los modelos. |
| Después de auditar el corpus | Continuar #49 sin tocar detectores ni evaluadores. | [#51](https://github.com/SantiagoMB7766/Sanvic/issues/51): comparar los dos modelos con protocolo fijo, negativos, iluminación y oclusión. | Manifest de versiones y tiempos comparable; no coordinan cambios de defaults durante el ensayo. |
| Tras autorizar fase 3 | [#53](https://github.com/SantiagoMB7766/Sanvic/issues/53): alertas revisables con eventos sintéticos y pruebas de saturación, sin backend definitivo. | [#52](https://github.com/SantiagoMB7766/Sanvic/issues/52): validar un evento observable tras #51, con calibración o incertidumbre explícita. | Mismo contrato congelado; #53 no espera a #52 para sus pruebas sintéticas. Unir las líneas solo al validar la integración real. |

Después: #54 backend/persistencia → #55 interfaz; #56 piloto espera #49, #52 y #55; #57 escala después del piloto; #58 exige evidencias del piloto y capacidad. El desarrollo de cámaras y la optimización neuronal deben acordar presupuestos, pero pueden medirse por separado. `cli.py`, contratos, configuración, manifiestos de métricas, CI y pruebas transversales requieren coordinación previa. Ver [flujo de desarrollo](DEVELOPMENT_WORKFLOW.md).

## Pendiente de acuerdo

Aprobar los contratos v1 y la política de compatibilidad; validar el evento físico ya definido en [T01](SANTIAGO.md) y sus criterios; fijar protocolo de corpus, permisos de datos, privacidad, derechos de uso y revisión humana; acordar presupuestos operativos, criterios de entrada al piloto y titularidad/licencia del software. Estos acuerdos no cambian la protección de `main` ni autorizan servicios de pago.

La [referencia inicial de captura](CAPTURE_RESILIENCE_AUDIT.md) precede al contrato de fuente, reloj, huecos, estado y cancelación de [#49](decisions/0017-supervised-capture.md). Esa aprobación no resuelve los demás contratos de #48.
