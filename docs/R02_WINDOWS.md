# R02 · Regresiones del equipo Windows

La suite general se ejecuta en PowerShell desde la raíz con Python 3.12 y las
dependencias de desarrollo instaladas según [la guía](WEBCAM_DEMO.md).

```powershell
.\.venv\Scripts\python.exe -m pytest -q -rs
```

El ensayo de distribución crea dos versiones locales con Git, comprueba los
archivos y el SBOM, detecta el cambio de almacenamiento, rechaza la versión
alterada, retira la copia dañada y vuelve a comprobar el original fijado.
No instala ni activa un backend. En Windows se usa lectura bloqueada sobre
NTFS local. Para probar la transferencia se calcula la huella de origen de
forma independiente antes de dividir. La prueba de medición simula un reloj
de supervisión sin avance durante una operación muy corta.

Las operaciones del supervisor que requieren UID, permisos Unix o entrega
de descriptores siguen probándose en Linux y macOS. El catálogo persistente
también requiere POSIX. Los bits Unix no certifican una ACL de Windows.
Los ensayos de sustitución cubren el cierre del descriptor en todos los
sistemas y la sustitución mientras está abierto en POSIX.

R02 sigue abierto. La regresión de archivos no demuestra la transición del
servicio en ejecución ni su retirada efectiva. Falta acreditar la matriz de
candidato final, autorización, host y degradación con la evidencia de retirada
de #412. No repetir por rutina las mediciones del Aorus ni abrir TEST.

## Ensayo local con YOLOX-S

Desde la raíz, con el modelo aprobado ya instalado, se puede comprobar el
ciclo completo de la demo sin abrir la cámara ni ejecutar toda la suite.

```powershell
.\.venv\Scripts\python.exe -m tools.r02_probe
```

En macOS o Linux usa el Python de tu entorno con `-m tools.r02_probe`.
El archivo por defecto es `models/public/yolox_s.onnx`. Para otra ubicación
local indica `--model`. No se descarga nada ni se cambia el archivo aprobado.

El ensayo exige ausencia de detecciones en negro y detección de STOP en el
dibujo de control. Retira el adaptador y comprueba su liberación en Python y
el bloqueo de nuevos envíos. Intenta cargar una copia temporal de ceros del
mismo tamaño, exige su rechazo y restaura el modelo aprobado. Vuelve a probar
ambos controles y compara las detecciones con las iniciales. Solo emite el
JSON de éxito si se cumplen todos los pasos. Un fallo sale con código distinto
de cero. No hay vídeo, rutas locales ni detecciones individuales en el JSON.

El informe es un diagnóstico local de esa ejecución. No acredita liberación
de toda la memoria nativa, retirada remota de un proceso, calidad con objetos
reales ni reversión de la base de datos. Para la retirada durante inferencia
hay pruebas con un detector bloqueado en `tests/test_visual_live.py`.

## Matriz de relevo CPU

`python -m tools.r02_matrix` desde un checkout con las dependencias del lock.
Admite `--yolox` y `--nanodet`; sin argumentos usa los dos exports exactos
de `models/public`. En Windows:

```powershell
.\.venv\Scripts\python.exe -m tools.r02_matrix
```

La matriz crea un dominio temporal exclusivo. No usar ubicaciones de un
servicio. El adaptador reutilizable está en `sanvic.detector_lifecycle`;
`Authority.load` devuelve un `ObjectDetector` dentro de su contexto. El
custodio conserva el `State` de la concesión. `inspect()` coteja el diario,
no decide por sí solo si se debe cargar el modelo. Ejemplo de consumidor:

```python
from sanvic.detector_lifecycle import Authority, Candidate
from sanvic.detection import MODEL_ID

authority = Authority(journal_path, witness_path)
with authority.load(grant, Candidate(MODEL_ID), model_path) as detector:
    detections = detector.infer(frame, attempt_sha256)
```

Solo el custodio inicializa (`provision`, una sola vez) y concede
(`grant` con estado esperado, perfil y caducidad absoluta en ns).
`infer` conserva un recibo por intento; `detect` crea un intento distinto
por llamada. Para reintentos usar siempre la misma clave con `infer`.
No se almacenan imágenes ni cajas en el diario. Confirmar un recibo es la
publicación **local**, no permiso para retransmitirlo. El consumidor externo
necesita su propia barrera atómica. No conectar esta vía a Jobs ni habilitar
el servicio por el mero resultado de la matriz.

- Un único trabajador por dominio. `stop` serializa la retirada contra las
  publicaciones sin esperar al forward. Con el contexto abierto `drained`
  falla; reintentar tras el cierre o la terminación comprobada. No forzar la
  interrupción de OpenCV dentro de otro hilo. `retired` bloquea el SHA del
  export aunque cambie la receta; `replaced` y `degraded` requieren otra
  generación y concesión explícita. Ni el reinicio ni el rollback las crean.
- El perfil liga export, ajustes, versión del adaptador, OpenCV, NumPy y
  presupuesto opcional de cálculo. La pérdida del recurso, un error del
  detector o superar el límite de `detect` degradan el perfil cargado. Si
  falla una transacción no hay salida; verificar el estado antes de reintentar.
  Una orden de parada fallida no puede darse por confirmada.
- Dos ubicaciones estables en almacenamiento local fiable con directorios
  privados, reloj de confianza, SQLite en modo `DELETE`, sincronización `FULL`
  y commit multidatabase. El testigo y su bloqueo `.host` quedan bajo custodia
  fuera de la restauración del diario. No sustituir archivos en uso. Con el
  host parado, restaurar solo una copia que coincida con el testigo y pase
  `inspect`. Una restauración conjunta del testigo y el diario, un reloj falso
  o un escritor con acceso a ambas ubicaciones exceden el modelo. No regenerar
  el testigo a partir del diario.
- Coste acotado: máximo 4.096 recibos por dominio; para confirmar se relee el
  modelo y se coteja la cadena completa de recibos. Al agotarse, denegar.
  No es un perfil de latencia de cámara ni hay rotación automática.

**Mac arm64 · 20/12.** Python 3.12.15, OpenCV 4.14.0, un hilo, OpenCL
desactivado. Modelo ausente, corrupción de igual tamaño, receta incorrecta,
restauración atrasada con y sin cambio de generación: rechazados. El hijo
terminó un forward YOLOX-S antes de la barrera y no pudo publicar después
ni volver a inferir. Se exigió su cierre antes del relevo. NanoDet sustituyó
al original y quedó retirado por identidad. Un presupuesto deliberadamente
imposible de 1 ns provocó degradación. Una concesión nueva restauró YOLOX-S
con detecciones idénticas. Generaciones 0–12, seis recibos exactos y cero
inesperados por lectura SQL independiente. La corrida duró 2,07 s, pico del
padre 752.058.368 B, sin sumar el hijo. Son controles negro y STOP generados;
no miden calidad o estabilidad prolongada. El resultado acredita esta ruta
local, no que la autoridad del consumidor final ya la utilice.
