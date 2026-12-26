# Verificación local de bytes del corpus

`python -m sanvic.corpus_media` comprueba que los archivos locales explícitos coinciden con los SHA-256 del manifiesto. Es preparación independiente de #50 y complementa [CORPUS.md](CORPUS.md) y [CORPUS_PROTOCOL.md](CORPUS_PROTOCOL.md). No modifica sus formatos ni sus resultados. No abre un decodificador, cámara, modelo o conexión de red, ni busca archivos por su cuenta.

## Índice privado y raíz explícita

Mantener este índice fuera de Git, junto al expediente privado del corpus. JSONL UTF-8 ordenado por `session_id`, sin duplicados ni líneas vacías:

```json
{"kind":"media_index","schema_version":1}
{"kind":"media","session_id":"demo01","relative_path":"clips/demo01.mp4"}
{"kind":"end","sessions":1}
```

La lista de sesiones debe ser exactamente la del manifiesto actual, en el mismo orden. Las rutas son relativas a una raíz local proporcionada expresamente. Se rechazan rutas absolutas, URLs, `.`/`..`, segmentos vacíos, barras inversas, caracteres de control y más de 1024 bytes UTF-8. Los enlaces resueltos deben permanecer dentro de la raíz. Solo se leen archivos regulares no vacíos; un directorio o FIFO no es un medio válido. El manifiesto de corpus v1 sigue sin aceptar rutas.

```bash
python -m sanvic.corpus_media \
  --manifest /ruta/privada/corpus-manifest.jsonl \
  --media-index /ruta/privada/media-index.jsonl \
  --media-root /ruta/privada/medios \
  --max-file-bytes 1073741824 --max-total-bytes 4294967296 \
  --report reports/media-check-01.json
```

Crear antes `reports/` y elegir una salida nueva. Los límites por defecto son 1 GiB por archivo y 4 GiB en total; se pueden cambiar explícitamente y deben ser enteros positivos menores que 2**63. En PowerShell escribir el comando en una línea o usar su continuación de línea, con el Python del entorno. No se descargan ni se publican medios.

## Comprobaciones y alcance del informe

Se leen ambos inventarios con el parser acotado existente, con hasta 10.000 sesiones. Se calcula cada hash desde los bytes del archivo, usando un único búfer reutilizable de 1 MiB. Los límites se revisan antes de abrir y durante la lectura; un presupuesto agotado no da lugar a una verificación parcial favorable. Se rechazan sesiones que faltan/sobran, fingerprints repetidos, identidades de archivo repetidas, hash incorrecto, cierres inválidos y cambios ordinarios de tamaño/identidad/mtime/ctime durante la lectura.

El informe contiene hashes de las dos entradas completas, bytes/sesiones verificadas, totales por partición y límites. No incluye rutas, IDs de sesión, cajas ni hashes individuales de medios. El resultado `media_bytes_verified=true` se refiere a los bytes leídos y al manifiesto exacto identificado; no garantiza que una lectura futura vea el mismo archivo. Conservar medios y metadatos congelados durante el estudio. Las huellas de informes privados tampoco se publican automáticamente.

Ejecutar también `corpus_audit` para grupos/referencias y `corpus_preflight` para los mínimos del estudio. Los informes deben tener el mismo `manifest_sha256`; el verificador de bytes por sí solo no revisa fugas entre grupos ni anotaciones. Los siguientes campos permanecen explícitamente en falso:

- `decode_alignment_verified`: ni el número de frames ni sus índices/timestamps se obtienen del vídeo. Un archivo de bytes que no sea un vídeo puede coincidir con el hash y pasar esta comprobación.
- `rights_verified`: un checksum no demuestra autorización, licencia ni consentimiento.
- `group_independence_verified`: la independencia real se revisa aparte, incluso si los hashes son diferentes.

La CLI devuelve 0 solo al completar el trabajo. Devuelve 1 ante entrada inválida, hash/cambio de archivo o fallo de E/S, sin publicar informe ni stdout de éxito. Usa la publicación exclusiva existente y limpia temporales ante fallos manejados; no garantiza durabilidad eléctrica o limpieza tras una terminación abrupta. Los errores CLI son genéricos para no exponer rutas privadas; la API ofrece errores de validación más específicos.

## Recursos y límites

El búfer de hashing no crece con el tamaño del archivo. Se mantienen además hasta 10.000 hashes/identidades, dos registros actuales y contadores por partición: memoria de metadatos O(S), lectura O(bytes). El tamaño del búfer no limita RSS, memoria del sistema de archivos ni recursos de futuras inferencias.

La raíz y la comprobación de metadatos ayudan a detectar errores y cambios ordinarios. No son un sandbox frente a modificaciones hostiles concurrentes, ni una garantía de plazo para E/S bloqueada. `O_NONBLOCK`/`O_NOFOLLOW` se usan donde existen; no convierten una lectura de disco o de un montaje en una operación cancelable. Ejecutar sobre archivos locales estables y de confianza.

Coste reproducido sobre bytes artificiales en [EXPERIMENTO_010.md](EXPERIMENTO_010.md). Las pruebas incluyen presupuestos, corrupción/cambios, rutas, sesiones, cierres tardíos, publicación, FIFO y memoria. Esto no completa C03/#50: siguen faltando medios autorizados representativos, alineación decodificada y revisión de grupos/anotaciones.


## Recortes revisados para derivados DEV

`sanvic.offline_reviewed_crop.ReviewedCrop` prepara una región rectangular
de un cuadro BGR **ya autorizado y orientado**, sin interpolación ni
conservar una vista del original. Es una pieza de preparación offline
para RETAIL26 y otros corpus; no decide privacidad, no ejecuta
detección de personas y no abre medios. Un rectángulo no garantiza
que los píxeles conservados carezcan de terceros.

```python
from sanvic.offline_reviewed_crop import ReviewedCrop

# Ejemplo generado, no una región de una grabación real.
region = ReviewedCrop(640, 480, 100, 80, 420, 400)
derivative = region.extract(already_oriented_authorized_frame)
source_box = region.to_source_box(reviewed_box_in_crop)
```

Las coordenadas son enteras, con extremos derecho/inferior exclusivos,
sobre el cuadro en orientación de visualización. Rechaza dimensiones
distintas, rectángulos fuera de límites, tipos no válidos y cuadros de
más de 3840 × 2160 píxeles. La salida BGR es contigua y posee su memoria
(incluso si el recorte cubre todo el cuadro). No conserva audio ni
metadatos porque recibe solo un ndarray, no un archivo. No borra el
original de la memoria del llamador.

La geometría de cajas es normalizada respecto de cada marco. La vuelta
al original y el inverso de cajas completas conservan las fronteras;
las operaciones intermedias están sujetas al redondeo de float64.
Se rechazan cajas que atraviesen los límites al proyectarlas al recorte
y degeneraciones numéricas: no se inventan cajas visibles truncadas ni
se trata una caja exterior como negativo. Anotar y revisar el derivado
explícitamente antes de considerarlo exhaustivo.

Antes del uso real, documentar alcance, permiso por copia/derivado y
operador, origen, orientación, PTS exacto, rectángulo, receta de
codificación, vínculo original–derivado, hashes y revisión de todos
los píxeles retenidos. Mantener el grupo de procedencia; no distribuir
derivados en Git. No concede permisos ni completa C03–C05/M01–M03.
Las pruebas usan solo cuadros fabricados y no crean derivados reales.
