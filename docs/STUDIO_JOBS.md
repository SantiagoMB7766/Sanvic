# Studio · trabajos generados (candidato R3)

Ensayo local POSIX para el custodio. Requiere el entorno de Studio, frontend
compilado, PyAV 19.1.0, entorno neuronal local compatible con PyAV en un
subproceso, DINOv2-S verificado, paquete CPU V4 congelado y fixture generada
#288. Sin descarga ni elección de vídeo externo. El [diseño](decisions/STUDIO_JOBS.md)
necesita cotejo independiente antes de integración o habilitación.

El custodio aporta `SANVIC_LAB_PACKAGE`: tres SHA-256 hexadecimales separados
por `:` en orden `visual_adapter.py`, `fuente/motion.py`,
`head-flowbase_strict.npz`, de su manifiesto de confianza independiente.
No calcularlo del paquete que se pretende acreditar. Usar rutas absolutas
y un intérprete neural que ejecute el checkout actual.

```sh
python -m tools.studio --lab-generated-jobs --open-local --actions \
  --generated "$SANVIC_GENERATED_ROOT" \
  --dino "$SANVIC_NEURAL_PYTHON" "$SANVIC_DINO_WEIGHTS" \
  --generated-v4-worker "$SANVIC_DRAWING_ADAPTER"
```

1. Abrir la URL de loopback y seleccionar el `access.json` recién emitido.
   No compartirlo. El perfil revisor ve **Trabajos locales**. Este modo
   sustituye el catálogo 50/265 por el laboratorio; el lanzador habitual
   conserva su recorrido. No combinar con `--example` o `--rehearse-import`.
2. Elegir 24 s (600) o 60 s (1500), leer la concesión e iniciar. El cuadrado
   se ancla automáticamente al principio de cada segmento. El avance cuenta
   solo segmentos confirmados; cero durante la preparación es normal.
3. Mientras analiza, solicitar pausa. Esperar **En pausa** antes de cerrar.
   Cancelar interrumpe el intento y conserva el prefijo. Cerrar la pestaña
   no retira el permiso. Para salir del host, Control+C.
4. Antes de cinco minutos desde el inicio, volver a arrancar y seleccionar
   el **nuevo** archivo de acceso. Buscar el trabajo interrumpido y autorizar
   reanudación. No se amplía el plazo. Si caducó, iniciar otro trabajo.
5. Elegir una acción y recuperar su secuencia. Comparar inicio, confirmación
   y cierre con el PTS global. Flechas para navegar, espacio para reproducir.
   La ventana está limitada al segmento. La caja es una hipótesis de
   seguimiento; los scores no son probabilidades calibradas. Calentamiento,
   pérdida y abstención no equivalen a ausencia de actividad. Solo se listan
   acciones cerradas. No se evalúa conducta ni eficacia.
6. Confirmar, rechazar o marcar duda. Solo se acepta la primera decisión.
   Revocar o eliminar retira el acceso y borra resultados y decisiones
   locales del trabajo. No afecta al modelo ni al material de origen.

Validación sin pesos: `python -m pytest -q tests/test_studio_jobs.py
tests/test_mvp16.py tests/test_mvp16_eof.py`. En `frontend`, con las variables
anteriores y `SANVIC_PYTHON` apuntando al entorno del host:
`SANVIC_LAB_JOBS=1 npm run test:e2e -- -g 'laboratorio de trabajos'`.
Prueba real opcional con HOME temporal, sin traza ni capturas salvo directorio
privado elegido explícitamente con `SANVIC_LAB_SCREENSHOTS`.

## Mesa progresiva MVP20-22

[Propuesta y límites R3](decisions/STUDIO_PROGRESS.md). Con los recursos
anteriores, añadir `--lab-progressive` a `--lab-generated-jobs`. Sin vídeo
externo. En Trabajos locales autorizar la mesa de 24 s e iniciar. La imagen
entrante es muestreada, no una inferencia. El progreso persistente avanza al
verificar cada tramo; la última confirmación muestra una hipótesis local
sobre su propio cuadro, nunca sobre la entrada posterior. Alternar caja y
trayectoria. La ventana de revisión se recupera con el turno libre.
Para objetos, en Perfiles seleccionar YOLOX-S o NanoDet verificado y Analizar:
es otro dibujo. No existe enlace entre esa señal y la acción de la mesa.

Una pasada independiente de la prueba de navegador, macOS arm64, CPU,
Python 3.12.15 del host, NumPy 2.5.5, trabajador serial, un hilo Torch.
`Jobs.command(start)` hasta liberación del turno, sin navegador, SQLite
temporal: 600 en 29,46 s (20,37 FPS incluido arranque). `ru_maxrss` de hijos
537 575 424 B, no suma del árbol. Sin estimación de variabilidad.

| Tramo | Entrada FPS | Consumo FPS | Scores/s | Captura a consumo p50 / p95 ms |
|---|---:|---:|---:|---:|
| 0–255 | 23,15 | 23,17 | 22,81 | 30,71 / 36,93 |
| 256–511 | 22,59 | 22,67 | 15,59 | 30,27 / 34,52 |
| 512–599 | 23,18 | 23,25 | 22,20 | 30,57 / 32,98 |

Entrada: intervalos entre entregas. Consumo y scores: cuadros consumidos
y filas puntuadas respectivamente por tiempo desde primera entrega a último
retorno del consumidor del tramo, antes del commit. Los percentiles no
incluyen persistencia ni pantalla. El navegador mide cargas de imagen, no
refrescos físicos. Cero huecos en la agenda, 512 filas puntuadas, 76 cuadros
con pérdida, 12 de calentamiento. Una propuesta de cada clase, sin duplicados
ni puentes y un EOF sin cierre. No demuestra eficacia ni 25 FPS sostenidos.

Pruebas: `python -m pytest -q tests/test_studio_progress.py tests/test_studio_jobs.py`.
Para el E2E anterior añadir `SANVIC_LAB_PROGRESSIVE=1`; comprueba también
entrada antes del primer commit, caja y proyección SVG en dos anchos.
