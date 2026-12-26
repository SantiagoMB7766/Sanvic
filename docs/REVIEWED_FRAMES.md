# Preparar cuadros revisados de un vídeo local

`tools.reviewed_frames.derive` genera una secuencia de PNG para anotación,
con índice original y PTS absolutos. Permite conservar un cuadro completo o
aplicar un recorte distinto en cada posición autorizada. Los saltos permanecen
explícitos. Los PNG se codifican a partir de los píxeles BGR orientados;
se excluyen audio, pistas auxiliares y metadatos de origen. La secuencia
carece de evidencia de continuidad entre cuadros.

## Puertas de entrada

1. Verificar fuera del programa el permiso para leer y decodificar la copia
   **completa**, generar cada derivado, conservarlo y usarlo con el operador
   y finalidad previstos. Retener ante dudas sobre terceros. Comprobar
   visualmente cada región, también cuando el fondo cambie. La selección
   no detecta personas ni habilita inferencia. Mantener el grupo de origen
   para todas las variantes.
2. Recuperar de la revisión el SHA-256 del original, ancho y alto codificados,
   `DISPLAYMATRIX` completa (tupla de nueve enteros o `None` si está ausente),
   base de tiempo `Fraction`, tupla de PTS nativos y límite exclusivo en ticks.
   Para cada índice aprobado aportar `ReviewedCrop` y SHA-256 de los bytes
   BGR contiguos **después** de orientar y recortar, obtenidos del cuadro
   revisado antes de producir el lote. Un digest del PNG tiene otro significado.
3. En una carpeta privada local de escritor único fuera de Git, con código y
   entorno de confianza, usar Python 3.12 y PyAV 19.1.0 opcional junto al
   entorno de visión. El lector PyAV se ejecuta en un proceso separado del
   OpenCV del padre. Iniciar desde la raíz del checkout. No se instala ni se
   descarga nada durante el uso.

```python
from tools.reviewed_frames import Plan, Selection, derive, verify

selection = tuple(Selection(i, crop, bgr) for i, crop, bgr in reviewed)
plan = Plan(source_sha, width, height, matrix, unit, ticks, end_tick, selection)
# La custodia autentica la revisión y comprueba su vigencia en cada consulta.
receipt_sha = derive(source_path, new_private_folder, plan, custodian.current)
verify(new_private_folder, plan, receipt_sha)
```

`current(plan.digest())` debe comprobar contra el compromiso **externo** del
plan, operador, acceso, finalidad y retirada. Se exige `True` antes de abrir,
al consumir cada posición, antes de escribir y antes de publicar. Una
operación nativa o lectura ya iniciada puede continuar. El custodio gestiona
retirada, limpieza tras interrupción abrupta y custodia independiente de
`receipt_sha`. Volver a comprobar acceso antes de cada `verify`. La relectura
contrasta archivos, bytes PNG, geometría, PTS y BGR; la revisión humana de
utilidad y alcance del resultado sigue siendo obligatoria.

## Límites

Original hasta 128 MiB cargado en memoria en el hijo, una pista de vídeo y
hasta 4352 cuadros de 3840×2160 o vertical equivalente. Se exige orientación
constante, agenda admitida por `plan_segments` y 1–256 índices ordenados
con hasta 128 millones de píxeles seleccionados en total. No se garantiza
un máximo de RSS o tiempo de llamada nativa. Reservar espacio de trabajo,
usar almacenamiento privado estable y aplicar supervisión externa. No usar
en un directorio con escritores concurrentes ni sobre archivos no confiables.
No se ejecuta un reproductor ni se interpreta el nombre como etiqueta.

Para cajas normalizadas utilizar `ReviewedCrop.to_crop_box` solo con cajas
enteras dentro del rectángulo autorizado. Ante un cruce de borde, revisar
la anotación sobre el derivado. No recortar automáticamente una referencia.
Pruebas: `python -m pytest -q tests/test_reviewed_frames.py`.
