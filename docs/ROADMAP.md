# Roadmap
- 0.1: motor local, memoria acotada, pruebas y métricas experimentales.
  - Implementado: episodios de cambio visual y metadatos temporales acotados; no son reconocimiento semántico de acciones.
  - Segunda revisión de errores/recursos completada en REVISION_002.md. La estabilización añade medición de hilos OpenCV, diagnóstico de captura, timestamps de archivo con estimaciones explícitas y lock de desarrollo; ver [decisión 0014](decisions/0014-core-stabilization.md).
- 0.2: comparar modelos ligeros de objetos en escenas controladas y verificar licencias.
  - Parcial: adaptador YOLOX-S local con integridad verificada, presupuesto neuronal y demo sintética. Implementados evaluador por clase, JSONL/alineación/exportación completa e informes incrementales por sesión. Comparador de configuraciones implementado con validación de referencia/partición/umbrales y cobertura. Experimento de cadencia sintética 1/5 FPS completado con datos numéricos. Ráfaga neuronal acotada implementada como opción y ensayada en EXPERIMENTO_005.md. Barrido de fase/duración/fondo y contraste neuronal acotado completados en EXPERIMENTO_007.md. Particiones por grupos y controles/distractores/repeticiones/huecos implementados; compensación opt-in comparada en EXPERIMENTO_008.md, con más CPU ligera y menos admisiones/JPEG. NanoDet FP32 opt-in con contrato/licencia/integridad verificados y comparación aislada completada en EXPERIMENTO_009.md: menor coste y pérdida de detecciones al umbral fijado en el dibujo, sin cambiar YOLOX-S por defecto.
  - La [auditoría de corpus](CORPUS.md) ya valida manifiestos, soporte y cobertura; falta aplicarla a un corpus representativo autorizado e independiente.
- 0.3: comprensión temporal de eventos físicos, calibración e incertidumbre.
  - Base matemática parcial: evaluador de presencia binaria anotada con cobertura, primera observación y censura de clips/huecos. No clasifica incidentes ni estima incertidumbre real.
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
