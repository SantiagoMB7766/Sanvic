# Recepción y cotejo de revisiones de imágenes

`sanvic.review_intake` comprueba las propuestas exportadas por el revisor local
de imágenes de corpus 002 y reutiliza `review_agreement` para compararlas. Lee
JSONL local, sin abrir imágenes, modelos, predicciones ni conexiones de red.
Es un diagnóstico para el custodio; nunca crea referencias finales ni verifica
que quien envía una propuesta sea humano o independiente.

```bash
python -m sanvic.review_intake \
  --manifest /ruta/local/manifest.jsonl \
  --provenance /ruta/local/provenance.jsonl \
  --preliminary /ruta/local/preliminary-reference.jsonl \
  --review-a /ruta/local/revision-a.jsonl \
  --review-b /ruta/local/revision-b.jsonl \
  --min-iou 0.5 --report /ruta/local/recepcion-nueva.json
```

Los tres primeros archivos proceden de la versión original que conserva el
custodio. No reconstruirlos desde los hashes que declare el revisor. El mínimo
IoU es un parámetro explícito del diagnóstico, no un criterio oficial nuevo ni
una adjudicación. Elegirlo antes del cotejo; un emparejamiento no demuestra que
las cajas sean correctas, exhaustivas o exactamente iguales.

La herramienta comprueba los cierres de todos los flujos, los grupos y huellas
declarados con el auditor existente, las tres vinculaciones del export, la
partición, los índices y la lista ordenada de decisiones. Cada sesión debe
contener una imagen. Una decisión `reviewed` exige una fila; `uncertain` y
`pending` exigen que no exista, incluso si se pretendía exportarla vacía. Una
lista vacía solo cuenta como ausencia explícita dentro de una fila revisada.
Conserva las oportunidades pendientes y dudosas en el inventario y los
denominadores del cotejador, separadas de los negativos revisados.

El informe incluye conteos por decisión y por partición, cajas emparejadas y
sin pareja, filas presentes en una sola revisión y declaraciones de origen
experimental/no humano. Estas declaraciones no autentican personas ni
convierten una propuesta sin marca de IA en revisión humana verificada.
`usable_as_final_reference`, `independent_review_verified`, derechos y alineación
permanecen sin acreditar. No se copian al informe notas ni nombres de revisores.
El informe contiene IDs y hashes privados: conservarlo fuera de Git.

Perfil limitado al export existente de imágenes, una partición por fichero y
vocabulario COCO del lector actual. No importar con él las 14 clases de Y16,
vídeo, múltiples frames por sesión o propuestas del visor MVP16: requieren su
taxonomía y vinculación propias, sin conversiones implícitas. No modifica
particiones, lectores v1, evaluadores temporales, V4 ni autorizaciones TEST.

Código de salida 0 significa recepción estructural válida, aunque haya dudas,
omisiones o discrepancias. Código 1 significa entrada inválida, destino ya
existente o fallo de E/S; no se publica un informe completo. Usa la publicación
exclusiva existente; las entradas deben ser snapshots locales de confianza
bajo custodia durante la lectura. No es una frontera frente a escritores
maliciosos concurrentes.

## Aplicación privada del 15 de diciembre

Se aplicó al export del fundador y al export experimental IA ya recibidos,
con los originales de corpus 002 v4. Inventario: seis imágenes TRAIN; fundador
seis revisadas/cuatro cajas; IA cuatro revisadas/una caja y dos dudosas sin
filas. Cotejo diagnóstico IoU 0,5: cuatro filas comunes, tres vacías explícitas,
una caja emparejada, dos filas solo del fundador. No hay revisión humana B,
adjudicación final, representatividad ni particiones reservadas acreditadas por
este diagnóstico. Las tres coincidencias vacías son acuerdo entre propuestas;
no se elevan a negativos finales.

C03–C05 y T02–T04 permanecen pendientes. El porcentaje sigue en 8/25, 32 %.
Reutilizar el paquete ciego existente para la segunda persona autorizada; no
mostrarle la revisión del fundador, la experimental IA ni este diagnóstico
antes de recibir su export. Después resolver discrepancias y documentar los
controles humanos correspondientes antes de congelar referencias.
