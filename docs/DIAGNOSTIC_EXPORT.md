# Diagnóstico técnico exportable

Desde el checkout y con las dependencias de operación instaladas:

```bash
python3.12 -m sanvic.local_ops.diagnostic --state-dir /ruta/instancia-sintetica \
  --output /ruta/privada/diagnostico.json
```

El informe JSON v1 se publica localmente en un archivo nuevo (`0600`). Incluye sistema (sin nombre de equipo), espacio del volumen, RAM física, dependencias de diagnóstico y versiones principales registradas al instalar, salud HTTP, CPU/RSS de procesos gestionados, estado de SQLite y conteos de copias según metadatos. `metadata_only` no acredita el SHA ni la integridad SQLite de una copia. Los errores recientes se cuentan por códigos autorizados de ciclo de vida; no se leen logs libres ni contenido de eventos.

El historial técnico es `not_available` mientras ningún actualizador genere `update-history.json`. El formato opcional v1 es un objeto `{"format": 1, "entries": [...]}`; el informe solo incluye los últimos 20 registros con `outcome` (`activated`, `rolled_back`, `rejected` o `interrupted`), `from_version` y `to_version`. No lee credenciales ni incluye tokens, rutas, puertos, PID, nombres de copias o etiquetas. Un resultado `null` representa una observación que no está disponible. RSS procede de `ps` y puede incluir páginas compartidas; el uso de CPU no es consumo de energía.
