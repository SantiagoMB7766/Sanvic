# Vista previa de detecciones sin parpadeo

Corrección solicitada por Santiago en #63. Afecta a la demo de inferencia OpenCV, no al frontend de producto de Miguel ni al ritmo de inferencia.

## Comportamiento

Con `--preview`, la CLI conserva las cajas y scores de la última inferencia durante un máximo de 1,5 s por defecto. Los vuelve a dibujar sobre cada nuevo fotograma de vista previa hasta que llega otra inferencia o caducan. La etiqueta lleva fondo oscuro para que sea legible y la imagen indica la edad del análisis y cuándo se está reteniendo el resultado.

`None` significa que no se ha inferido ese frame: permite conservar la presentación. Una inferencia explícita `()` significa que la red no devolvió objetos y borra las cajas inmediatamente. No se convierte la caché gráfica en observaciones nuevas, métricas, eventos, exportaciones o inferencias. El export JSONL sigue diferenciando un frame omitido de uno inferido vacío.

```bash
python -m sanvic.cli --source webcam --model models/public/yolox_s.onnx --seconds 60 --preview
```

`--preview-hold-seconds` acepta un número entre 0 y 5. Con 0 solo se dibujan resultados del fotograma inferido, como antes. La caducidad toma el mayor tiempo transcurrido entre el reloj de vídeo y el reloj monotónico local. Un cambio de resolución o un hueco señalado por el motor invalida la caché; una nueva inferencia válida puede llenarla de nuevo.

Las cajas representan la **última posición observada**. No siguen un objeto en movimiento entre inferencias, no identifican personas y no calculan un nuevo score en cada frame. El score no es la exactitud real del sistema ni una probabilidad calibrada. Los resultados caducados desaparecen, aunque no haya otro análisis.

## Recursos y compatibilidad

Se conserva un único tuple de hasta `max_detections` detecciones, con su geometría, dos relojes y tamaño. No se guardan imágenes, listas históricas, IDs ni trayectorias. La vista previa reutiliza la copia de imagen que ya creaba la CLI; el nuevo renderer dibuja en esa copia. Estado O(K) con K <= 300; con el límite por defecto K <= 50. Los resultados anteriores se liberan al sustituirse o caducar.

El modelo, hilo OpenCV solicitado, selección/cadencia, exports JSONL y métricas de objetos no cambian. Sí se dibujan más cajas/etiquetas entre inferencias: no se promete coste gráfico cero. [Experimento 011](EXPERIMENTO_011.md) conserva mediciones repetidas y conteo de inferencias idéntico. La comprobación no mide la webcam física ni el compositor de Windows.

La PR #62 de Miguel conserva `cli.py`; se revisó el alcance y se comprobó la combinación del arreglo con su captura supervisada en un checkout temporal separado. No se modifican sus módulos o su rama.

## Lanzadores del checkout actual

Ver [WEBCAM_DEMO.md](WEBCAM_DEMO.md) para PowerShell, CMD, Ubuntu y WSL. Los lanzadores nuevos llaman a la CLI existente con perfil equilibrado de contornos (personas prioritarias a 96 px, otros objetos a 64 px, hasta dos intentos); `--fast` conserva el rápido, `--detail` el estándar (96 px/cuatro) y `--boxes` solo cajas. La CLI mantiene el perfil estándar por defecto. `Prepare-Webcam.cmd` prepara Windows explícitamente; la ejecución no instala ni descarga. No modifican el empaquetador histórico.

## Lanzador Windows histórico

`tools/build_webcam_bundle.py --output /ruta/nueva/Sanvic-Webcam-Estable.zip` crea el ZIP con CMD, instrucciones y código de la demo. Se puede fijar el commit con `--revision`. No incluye modelos, entornos, datos, credenciales o grabaciones. El manifiesto de contenido incluye hashes de los archivos.

Al extraer todo y abrir `Probar-Sanvic.cmd`, se utiliza el Python y el modelo que el lanzador anterior ya preparó bajo LocalAppData. El script de entrada carga el paquete incluido junto a él, sin sustituir el instalado. No instala dependencias, no accede a Internet ni modifica la caché o el acceso directo anterior. Si falta esa preparación, pide ejecutar primero el lanzador original. No cambia la política de PowerShell ni requiere administrador. Q cierra la imagen; el límite del lanzador es una hora.

Se validó el ZIP y se ejecutó el paquete extraído con el entorno Linux existente. El CMD, la webcam y la ventana física de Windows siguen pendientes de prueba en ese equipo. La ausencia de una instalación preparada o dependencias dañadas produce un error visible sin iniciar una reinstalación oculta.

## Contorno aproximado experimental (#138)

`--preview-contours` requiere `--preview` y modelo local explícito.
En el perfil estándar de la CLI se aplica a las primeras cuatro cajas de una inferencia nueva, antes
de dibujar otras anotaciones. Una iteración GrabCut en región acotada a
96 píxeles por lado estima primer plano por color y fondo circundante.
Se etiqueta «contorno aprox.»; si el recorte, soporte, geometría o
OpenCV no permiten un polígono admisible, se conserva la caja.
La revisión de #140 retiene únicamente los polígonos de la última inferencia
en gris con etiqueta «contorno previo» y edad del análisis. No son la
silueta actual; pueden quedar desplazados si el objeto se mueve. Comparten
la caducidad de PreviewCache y se borran ante inferencia vacía, hueco,
cambio de resolución o nueva inferencia. No se recalculan sobre frames
omitidos; el máximo es cuatro polígonos de 256 vértices int32 (8192 bytes
de coordenadas, más objetos Python/NumPy). No se conservan frames, máscaras
ni historial. No es segmentación neuronal, no mide calidad real ni modifica
scores, cadencia configurada, exports o eventos. El coste gráfico adicional
puede afectar la cadencia efectiva de una fuente en vivo.

```bash
python -m sanvic.cli --source webcam --model models/public/yolox_s.onnx --seconds 60 --preview --preview-contours
```

El lanzador CMD original mantiene el modo de cajas. El comando usa el código
actualizado, no actualiza automáticamente una copia instalada. No hay
pesos/dependencias nuevos. La calidad visual y el coste en Windows con
webcam real no están comprobados. [Experimento 024](EXPERIMENTO_024.md).
Una futura segmentación de instancias necesita modelo autorizado, referencias
de máscaras independientes y evaluación de calidad/coste antes de sustituir
las cajas; la aproximación clásica no es esa validación.

## Perfil visual equilibrado

La demo usa el perfil `balanced`: hasta dos intentos por inferencia, prioridad a personas (clase COCO 0), 96 px para ellas y 64 px para otros objetos. El orden de detecciones, scores y cajas no cambia. `--fast` recupera el perfil rápido y `--detail` el estándar; `--boxes` desactiva GrabCut. La CLI directa mantiene estándar. Las regiones ambiguas siguen usando cajas; no se inventan máscaras. La vista previa y la inferencia siguen síncronas. Ver [ensayo 034](EXPERIMENTO_034.md).
