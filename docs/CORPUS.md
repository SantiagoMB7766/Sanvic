# Auditoría local de un corpus anotado

Ejecutar `sanvic.corpus_audit` antes de inferir sobre un corpus externo. Valida el inventario declarado y su correspondencia con referencias [JSONL de objetos](ANOTACIONES.md). Lee únicamente los dos archivos de metadatos: no abre vídeos, descarga datos ni ejecuta modelos.

## Formato del inventario

JSONL UTF-8, sin líneas vacías: una cabecera `{"kind":"corpus_manifest","schema_version":1}`, una fila por sesión y un cierre `{"kind":"end","sessions":N}`. Fila de ejemplo:

```json
{"kind":"session","session_id":"demo01","group_id":"setup01","partition":"test","frame_count":3,"video_sha256":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}
```

- `session_id` y `group_id` son IDs técnicos según el formato de anotaciones. Ordenar las sesiones lexicográficamente por `session_id`; no repetirlas. Mantener en el mismo grupo toda grabación que comparta origen, montaje, recreación o contexto que pueda filtrar información entre particiones.
- `partition` admite `train`, `validation` o `test`. Un grupo no puede aparecer en más de una. Se permiten particiones vacías para auditar corpus parciales; quedan visibles en el informe.
- `frame_count` es el número declarado de fotogramas decodificados en el orden utilizado al anotar. Cada índice de referencia debe pertenecer a la sesión y estar entre cero y `frame_count - 1`.
- `video_sha256` contiene 64 dígitos hexadecimales minúsculos. Para un corpus real, calcular el hash sobre los bytes del archivo local autorizado durante la preparación del inventario. Se rechazan hashes declarados repetidos incluso dentro de una partición. La herramienta **no verifica los bytes**, ni detecta duplicados re-encodeados, recortados o mal declarados. La separación por grupos tampoco demuestra independencia, derechos de uso o consentimiento.

El informe incluye hashes de ambas entradas completas y totales por partición: grupos, sesiones, fotogramas declarados, anotados y sin anotar. Para cada clase observada se cuentan cajas, fotogramas y sesiones. Solo se cuenta como negativa una sesión con **todos** sus fotogramas anotados explícitamente con listas vacías. La cobertura se puede calcular como `annotated_frames / declared_frames` cuando el denominador es positivo. Las clases sin evidencia no aparecen en `per_class`; las ausencias de anotaciones no se transforman en evidencia negativa.

La auditoría retiene una fila anotada a la vez y limita el inventario a 10.000 sesiones. No acepta rutas de medios en el manifiesto. El JSON de resultados no incluye IDs, cajas ni rutas. La salida se publica solo después de validar el cierre y contenido de ambos flujos; `--report` exige un destino nuevo.

## Ejemplo sintético

Los siguientes datos reproducen el ejemplo matemático del repositorio. La huella ficticia se usa solo para ilustrar el contrato:

```bash
mkdir -p reports
cat > reports/corpus-demo-manifest.jsonl <<'EOF'
{"kind":"corpus_manifest","schema_version":1}
{"kind":"session","session_id":"demo01","group_id":"setup01","partition":"test","frame_count":3,"video_sha256":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}
{"kind":"end","sessions":1}
EOF
.venv/bin/python -m sanvic.corpus_audit \
  --manifest reports/corpus-demo-manifest.jsonl \
  --annotations examples/objects/reference.jsonl \
  --report reports/corpus-demo-audit.json
```
