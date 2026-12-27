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

## Reloj de los segmentos y reanudación

El lector de Studio conserva hasta 256 ternas de tiempo por segmento, sin
guardar imágenes adicionales. Antes de confirmar el segmento en SQLite,
exige el recibo de fin de decodificación y coteja el reloj del trabajador
con cada terna original (tick, numerador y denominador). Un trabajador de
control que omite el campo recibe el registro del decodificador. Una lista
vacía, incompleta o reescalada de forma equivalente se rechaza.

Al recuperar cada segmento se comprueban origen, posición, tamaño, PTS
globales e instantes locales exactos a 25 Hz. La relectura comprueba la
coherencia temporal. El recibo histórico por sí solo no permite reconstruir
la representación nativa de cada terna. Si el diario antiguo es incoherente,
iniciar un trabajo nuevo. Un fallo antes de guardar permite reanudar desde el
último segmento confirmado mientras siga vigente la concesión.

La identidad conserva los bytes JSON históricos. Se reutiliza solo el sufijo
de agenda de 600 o 1500 cuadros. Cada autorización vuelve a consultar SQLite
y comprueba vigencia, retirada, propietario e intento como antes.
Pruebas sin pesos con PyAV y SQLite en POSIX:

```bash
python -m pytest -q tests/test_mvp16_clock.py tests/test_mvp16.py tests/test_mvp16_eof.py tests/test_studio_jobs.py
```
