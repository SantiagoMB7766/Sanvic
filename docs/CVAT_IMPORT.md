# Importación de referencias CVAT

Para fotografías independientes en una sola tarea, usar `sanvic.cvat_collection`:
[procedimiento y correspondencia por imagen](PUBLIC_CORPUS_001.md). Reutiliza
el perfil de este importador; cada imagen se convierte en una sesión de un
fotograma, sin interpretar el orden como tiempo ni rellenar las omitidas.
En colecciones preparadas usar `--provenance prepared/provenance.jsonl`.
La comprobación opcional contrasta las dimensiones declaradas con las del
expediente de preparación vinculado al manifiesto por sesión y SHA-256 PNG.
No abre imágenes ni acredita que el XML corresponda al contenido visual.
Conservar el cotejo de bytes y la revisión humana; sin procedencia se mantiene
la compatibilidad anterior. La CLI de clips no cambia.

Preparación offline de #50, issue #73. Implementación propia compatible con un subconjunto del [formato CVAT for images 1.1](https://docs.cvat.ai/docs/dataset_management/formats/format-cvat/), proyecto [CVAT](https://github.com/cvat-ai/cvat) (núcleo comunitario MIT). No se incorpora código, modelos ni dependencias de CVAT: se reutiliza su formato documentado y el lector/escritor Sanvic existente.

Extraer exclusivamente frames de una grabación autorizada, conservando el índice decodificado de origen cero en nombres `frame_000000000000.png` (12 dígitos, sin ruta). Anotar y revisar en CVAT un task de imágenes no volteadas, solo rectángulos alineados. Confirmar independientemente correspondencia de bytes, índices, dimensiones, grupos, derechos y revisión de **todas** las imágenes exportadas. El ID de imagen de CVAT no es índice de vídeo; se usa el nombre canónico. No exportar imágenes no revisadas como negativas. Si hay anotaciones dispersas, crear task exclusivamente con el subconjunto revisado. Ordenar por índice de frame; no se reordena ni se inventan filas.

```bash
python -m sanvic.cvat_import --xml local/annotations.xml \
  --output reports/scene01.jsonl --session-id scene01 \
  --frame-count 100 --label person=0 --label 'stop sign=11' --reviewed
```

`--reviewed` es declaración del operador, no verificación automatizada. Las imágenes explícitamente vacías cuentan como referencias negativas revisadas; los índices ausentes se conservan como huecos. La salida requiere ruta nueva y se publica exclusivamente tras validar todo el task. Reutiliza el contrato JSONL v1; no incluye rutas, nombres de imágenes, atributos o datos del propietario. La etiqueta de clase se convierte explícitamente a índice contiguo del detector; cajas en píxeles se normalizan sin recortar. Cajas ocluidas se incluyen si se han revisado, no se imputan. Se rechazan tracks, atributos de objetos, otras formas, rotación no cero, duplicados, geometría fuera de imagen, mapeos desconocidos, XML incompleto y declaraciones DTD/CDATA/comentarios. Perfil estricto UTF-8, hasta 4 MiB por XML, 20.000 imágenes, 500 cajas por frame; el árbol XML completo se carga dentro de ese presupuesto de entrada, no es un límite de RSS. No abrir ZIP, descargar pesos, ejecutar inferencia ni leer medios. No modifica contratos compartidos.

Comprobar el resultado con `FrameReader` y `sanvic.corpus_audit`; aplicar además preflight y verificación de medios de #61 cuando se integren. Una exportación válida no acredita alineación real, derechos, independencia, representatividad ni calidad neuronal. Falta prueba con CVAT desplegado y referencias reales revisadas; no cerrar #50 ni sumar criterios por este puente.

La validación exige que `version`, `mode`, `flipped` y `size` sean valores escalares únicos. Se rechazan atributos de imagen fuera de `id/name/width/height` y texto inesperado en imágenes, cajas y raíz. Un stream binario con lecturas cortas se consume hasta EOF dentro del mismo presupuesto, sin aceptar un prefijo válido e ignorar contenido posterior. El límite es de bytes de entrada, no de RSS.

La [extracción exploratoria y el catálogo de clases](FRAME_EXTRACTION.md) ofrecen comandos locales para preparar nombres canónicos y consultar IDs existentes; no garantizan EOF limpio ni alineación entre decodificadores.

La lectura conserva el bytearray propio hasta decodificar y calcular SHA-256,
sin crear una copia completa de tipo bytes. El [experimento 023](EXPERIMENTO_023.md)
mide el bloque aislado de lectura, comprobación, hash y decodificación; no
implica reducción de RSS ni tiempo de inferencia. Las regresiones cubren BOM,
lecturas cortas, huella exacta y límite de bytes.

La revisión posterior de #137 calcula la huella exacta y libera el bytearray
antes de construir el árbol; libera el texto decodificado al terminar el
parseo. [Experimento 026](EXPERIMENTO_026.md): pico Python de la fase aislada
de lectura/hash/parseo de 4 MiB, 20.788.337→16.585.884 bytes (−20,2%).
No se mide RSS ni el importador completo. Se conservan el perfil XML, los
límites, el hash de bytes (incluido BOM) y la distinción de omisiones.
