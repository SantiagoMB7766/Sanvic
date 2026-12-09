# Laboratorio de concurrencia aislada · r3

[Pre-registro y acuerdo exacto en #48](https://github.com/SantiagoMB7766/Sanvic/issues/48#issuecomment-7554428304). La referencia usa el detector síncrono original; la candidata usa una única red en un proceso `spawn` supervisado por `CaptureProcess`. Los generadores de ambas rutas son los de #166. El pool de seis slots pertenece al adaptador del laboratorio (el precedente de seis slots está en el doble de #171). El productor presta una vista síncrona; la candidata copia a uno de dos slots compartidos fijos antes de devolver el control. Un comando de un byte entrega el índice al trabajador sin otra copia de BGR. La vista del trabajador es de solo lectura y el slot activo se libera solo después de recibir el resultado. Una oferta posterior puede sobrescribir el slot pendiente, jamás el activo.

La sonda de cierre usa un forward sustituido por un `recv` bloqueante en un socket separado en un proceso real; una variante ignora SIGTERM para exigir SIGKILL. El cierre usa Q/closed y el escalado existente, con constatación de `exitcode`, canales cerrados, recolección y PID ausente. El reset invalida antes de recibir el callback anterior y no permite reutilizar la ruta hasta recoger el proceso. Estos casos prueban control y propiedad, no reproducen un cuelgue interno de OpenCV.

## Reproducción y lectura

- CI de la rama en Ubuntu 24.04, Python 3.12.16 y lock de la base. La receta aprovisiona el ONNX público explícitamente y verifica tamaño y hash. El laboratorio solo acepta las dos escenas predeclaradas y un modelo local exacto.
- `SANVIC_CONCURRENCY_R3=1 python -m pytest -q tests/test_synthetic_acceptance_experiment.py tests/test_concurrency_r3.py`: oráculo original; propiedad, saturación, omisiones, reset, callbacks tardíos y cierre por Q/terminate/kill. Ejecutar en infraestructura aislada Linux.
- `python docs/experiments/concurrency_r3_runner.py /ruta/al/modelo.onnx directorio-existente-vacío`: matriz pareada predeclarada. Un fallo de presupuesto devuelve código distinto de cero y conserva la evidencia. No editar umbrales después de observarla.
- Cada `trace.json` lleva filas atribuibles, SHA-256 de BGR, marcas reales de forward y oferta del calendario monotónico, edad y recursos. `pairs.json` presenta controles por par y discrepancias (incluido hash del resultado ordenado). Export JSONL, referencia geométrica y reevaluación por partición `validation` se conservan aparte. Son escenas usadas en desarrollo: evidencia descriptiva de regresión, sin aceptación representativa.
- RSS: suma conservadora de máximos de los procesos (puede contar memoria compartida dos veces), más instantáneas de suma RSS a cada cuartil. Python: suma de picos trazados observados durante los resultados; no representa memoria nativa. CPU: padre + hijos recogidos. El presupuesto BGR mide slots propios; se informan aparte scratch del generador, canvas de letterbox, blob, salida del forward e IPC de resultados. La memoria nativa interna de OpenCV se refleja en RSS; no se atribuye byte a byte.

El artefacto `r3-synthetic-evidence` de CI guarda entorno, trazas, reevaluaciones, resultados de los pares y cierres. La receta no se promueve a CI general; el trabajo requiere cotejo independiente y no tiene autorización de merge.
# Correcciones aisladas sobre `43f4ddc`

El candidato original se conserva en #176. El
[diagnóstico hospedado](https://github.com/SantiagoMB7766/Sanvic/actions/runs/48378541045)
reprodujo +115–121 MiB de RSS y un salto frío de unos 209–212 MiB al
ejecutar el primer forward. En este ensayo se conservan los oráculos y
los presupuestos originales.

1. El padre de la candidata no carga OpenCV; el trabajador prepara con
   los generadores originales la plantilla de las escenas de regresión
   (estáticas durante los cuatro segundos usados), que pasa durante
   el arranque por un slot existente. Se verifica la huella y se
   contrasta cada píxel/tiempo contra los 100 frames originales. El
   hash inicial ONNX se calcula por streaming para ambas rutas.
2. Sobre lo anterior, otro job añade un forward de inicialización no
   publicable antes de declarar listo al trabajador. Se registra aparte
   y se incluye íntegramente en RSS, CPU y pico Python del proceso; no
   cuenta como oferta, publicación ni cobertura. Es una variante de
   laboratorio, no una política de runtime acordada.

Sobre `dd211ff`, la siguiente matriz mantiene la variante caliente.
La candidata arranca su CLI desde un `__main__` sin archivo, de modo
que `spawn` importa el módulo del trabajador sin ejecutar también el
arnés de evaluación del padre. La referencia conserva su invocación.
El proceso contado sigue siendo completo, incluido el arranque, la
verificación del modelo y el forward de calentamiento.
