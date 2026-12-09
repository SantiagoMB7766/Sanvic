# Diagnóstico DIAG-M-R3-MEM-20261209

[Pre-registro y conformidad](https://github.com/SantiagoMB7766/Sanvic/issues/48#issuecomment-7555658309).
Receta hospedada en `test/48-miguel-r3-memory-diag`, Linux Ubuntu 24.04, Python
3.12.16 y lock. No se integra. Usa solo las dos escenas sintéticas del
laboratorio y el ONNX público verificado.

- Controles de proceso fresco: intérprete, NumPy, OpenCV, bytes ONNX,
  red parseada con bytes todavía retenidos, bytes liberados y dos slots
  compartidos. Se registran CPU, fases con barrera, PID, VmRSS/VmHWM y
  el desglose de `smaps_rollup`; campos ausentes son nulos.
- Controles con y sin slots: primera inferencia fría y 11 calientes,
  mismo orden de imágenes. CPU de proceso por llamada a `detect`
  (incluye pre/postprocesado), ticks acumulados y cuantización;
  tiempos del supervisor y bytes de protocolo del diagnóstico separados.
- Además, ambas rutas de #176 congeladas se ejecutan sin parches en los
  dos ritmos predeclarados. Se conservan trazas completas, checkpoints
  por oferta y muestreo externo cada ~50 ms, con tiempos monotónicos
  padre/hijo y coste declarado del muestreador. Pueden escaparse picos
  transitorios; VmHWM aproxima el máximo individual, no el simultáneo.
  RSS menos PSS no mide exactamente duplicación dentro de estos dos
  procesos: PSS también reparte páginas con procesos externos.
- Los resultados de la matriz instrumentada son diagnósticos. El
  presupuesto de aceptación sigue siendo +64 MiB junto con todos los
  criterios r3 originales.
