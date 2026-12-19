# Estabilidad repetida del adaptador neuronal (DEV, O03/R02)

Arnés opt-in: no descarga pesos, abre cámaras, usa vídeos privados,
envía alertas ni cambia el productor. Reutiliza los dos adaptadores
verificados y DetectionSession. Un proceso conserva un único detector
y una sesión, con tres entradas BGR generadas (negro, STOP, STOP
desplazado) y una cola acotada. Cada ciclo tiene tres forwards y tres
entradas intencionadamente limitadas por cadencia. El reloj de la
sesión es generado; no equivale a duración de pared ni tiempo real.

## Ejecución reproducible

Desde checkout limpio con los pesos locales ya verificados según
[DETECTORES](DETECTORES.md) y [NANODET](NANODET.md), una ruta de informe
nueva fuera de Git y el entorno de dependencias bloqueado:

    python -m tools.detector_soak --detector yolox-s --model models/public/yolox_s.onnx --blocks 3 --cycles 2 --report reports/yolox-smoke.json
    python -m tools.detector_soak --detector nanodet --model models/public/nanodet.onnx --blocks 3 --cycles 2 --report reports/nanodet-smoke.json

Usar la ruta real del archivo NanoDet verificado si difiere del ejemplo.
Para Windows usar el Python del entorno existente. Los informes requieren
directorio padre existente y filesystem con enlace duro, no se reemplazan.
Las pruebas ordinarias usan dobles y no cargan pesos ni descargan nada:

    python -m pytest -q tests/test_detector_soak.py

Tras un smoke correcto y ventana autorizada, repetir por detector y host
con 60 bloques de 20 ciclos (3600 forwards y 3600 limitaciones), luego
ampliar si la duración de pared observada no cubre el perfil acordado.
Máximo 1440 bloques, 120 ciclos por bloque y 100000 forwards. No lanzar
una campaña larga automáticamente ni suponer una hora física por 3600
timestamps. La función no impone timeout al forward nativo; la supervisión
externa del proceso y la interrupción siguen siendo necesarias.

## Informe y decisión

- Huellas de los tres inputs, identidad del modelo, versión y revisión local;
  los SHA de bloques resumen secuencias de detecciones, no imágenes.
- Primera tanda como referencia, sin eliminar calentamiento; las demás
  deben mantener el mismo hash dentro del proceso. Diferencias exactas
  se registran, no se redondean para ocultarlas. Comparación entre hosts
  requiere inputs, configuración y tolerancias predeclaradas; no se
  presupone identidad de floats entre backends.
- Contadores de forwards, limitaciones, retención y expulsión acumulada
  comprobados en cada bloque; detecciones totales por bloque. Tiempo CPU
  y pared incluyen llamada, cadencia y cálculo del hash; tiempo de
  inferencia se obtiene aparte de la sesión. No es energía ni latencia
  de alerta.
- Memoria antes/después de carga y por bloque mediante el preflight nativo:
  Windows working set actual/pico; macOS pico RSS de vida del proceso.
  Linux conserva el pico getrusage y añade RSS actual de smaps_rollup
  cuando está disponible. Si no, el valor actual sigue siendo nulo.
  El estado disponible puede significar solo pico. Los dos contadores
  Linux tienen distinto método e instante y no se exige orden entre ellos.
  Un pico estable no descarta fugas; el RSS actual tampoco las demuestra.
- Salida 0: determinismo intra-proceso y disponibilidad de medida.
  Salida 2 con informe: divergencia o memoria no disponible. Error de
  presupuesto, carga, forward, mutación o contabilidad: error y sin
  publicación completa; un destino existente se conserva.
- Los perfiles y límites son diagnósticos. No equivalen a O03 ni a R02.

## Pendientes independientes de T02

O03: reutilizar las campañas Linux/Windows 48417106094/48417288633
(12/12 casos por host con los pesos reales). Este arnés añade un
procedimiento de duración, huellas intra-proceso y memoria Windows,
pero no reemplaza la ejecución prolongada de un candidato identificado,
la validación física/portabilidad de los hosts objetivo ni el presupuesto
del flujo completo. Conservar evidencia de carga, versión, perfil,
duración y salida; repetir en condiciones comparables.

R02: la matriz de arranque anterior cubre retirada, corrupción,
selección incompatible, desactivación explícita y restauración.
Faltan actualización y revocación del proceso ya cargado según la
autoridad acordada, candidato final, degradación y piloto. No simular
revocación por borrar un archivo mientras la red conserva pesos ni
modificar el mecanismo de autoridad en este arnés.

No abrir TEST/V4/M2, ni cambiar criterios o defaults. El entorno de
desarrollo de esta sesión no tiene los archivos ONNX ni checkout Git
completo (DNS); la prueba real queda pendiente, sin petición inmediata
a los fundadores.

## Sonda de RSS actual Linux (19/12)

16 pruebas focales locales, incluida lectura real de /proc/self/smaps_rollup.
En un proceso Python Linux sin modelos, RSS actual inicial 97.923.072 B,
114.708.480 B tras reservar y tocar 16 MiB, 97.927.168 B tras liberar;
el pico getrusage permaneció en 114.429.952 B tras liberar. Mediana de
50 lecturas combinadas: 290,596 microsegundos. Son medidas del proceso
local de prueba, no de inferencia ni una campaña de estabilidad. La lectura
es acotada a 16 KiB, rechaza unidades, duplicados y cifras inválidas;
si falla se conserva el informe nativo sin inventar memoria actual.
No se cambia el preflight compartido ni las claves del informe. No se
requieren dependencias nuevas. Ruff y suite integral pendientes de CI.
