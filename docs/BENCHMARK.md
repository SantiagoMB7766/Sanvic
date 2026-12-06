# Benchmark reproducible de recursos

Ejecutar desde el entorno virtual instalado:

```bash
python -m sanvic.benchmark --seconds 24 --repeats 5 --report benchmark.json
```

Usar una ruta bajo reports/ para resultados locales (crear la carpeta primero); no subir resultados privados. El JSON contiene configuración, versiones, ensayos individuales y mediana, mínimo, máximo y número de mediciones por modo. No contiene imágenes ni rutas personales.

Elegir una ruta nueva en cada ejecución. El benchmark rechaza un informe existente antes de iniciar procesos y publica el archivo completo mediante la salida temporal exclusiva compartida. Un error de cálculo/serialización no deja un informe parcial ni imprime un resultado como correcto. La API exige un número entero de repeticiones, sin aceptar booleanos como `True`.

Cada repetición genera la misma escena artificial de un rectángulo a 25 FPS y compara frecuencia fija de 25 FPS con adaptativa 2/10 FPS, manteniendo iguales los demás parámetros. Se ejecuta cada ensayo en un proceso nuevo, alternando el orden, con OpenCV limitado a un hilo y OpenCL desactivado. Este benchmark del motor ligero no carga el detector neuronal opcional; la inferencia se mide por separado en [Experimento 002](EXPERIMENTO_002.md). La generación de fotogramas se incluye en el tiempo medido; el arranque e importaciones no. El RSS máximo sí incluye el proceso completo, no únicamente el motor. RSS disponible en Linux/macOS, null en Windows; medir Windows con una herramienta externa validada.

CPU y tiempo de pared se miden por separado; el pico de payload del búfer no incluye objetos de Python ni buffers nativos. Los FPS son throughput offline, no latencia de alertas ni capacidad de cámaras concurrentes. El ensayo no mide energía ni precisión semántica. Para un TFG registrar hardware, estado térmico, versión/commit, carga del sistema y repetir bajo condiciones comparables. Los rangos son descriptivos, no intervalos de confianza. Mantener el benchmark fuera del procesamiento productivo.
