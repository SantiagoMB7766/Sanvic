# Ensayo de activación de backend sobre una instancia desechable (#103)

Dos ZIP internos revisados, sus SHA-256 aprobados, un wheelhouse fijado y el SHA-256 de OpenAPI acordado son entradas del ensayo. Los runtimes independientes se preparan localmente, se comprueban `pip check`, OpenAPI y el esquema y se ejecuta la matriz bidireccional antes de aceptar el par. Los commits y el perfil SQLite quedan en el resultado.

```bash
python3.12 -m tools.backend_transition \
  --previous "$ZIP_BASE" --previous-sha256 "$SHA_BASE" \
  --candidate "$ZIP_CANDIDATO" --candidate-sha256 "$SHA_CANDIDATO" \
  --wheelhouse "$WHEELS" --openapi-sha256 "$SHA_OPENAPI_APROBADO"
```

El ensayo genera su propia SQLite y credenciales desechables en una carpeta temporal sin opción de abrir una instalación existente. Usa el backend HTTP real en loopback. La barrera de admisión pertenece al controlador del ensayo: solo sus solicitudes autenticadas participan. No es un proxy de producción ni modifica la API compartida.

1. Rechazar un nuevo intento durante la pausa; comprobar que un drenaje vencido mantiene cerrada la admisión. Dejar concluir la escritura ya admitida antes de proseguir.
2. Drenar antes de detener el proceso propio. Entre runtimes exigir igualdad de identificador SQLite, versión y contenido de DDL. Arrancar y comprobar salud antes de reabrir la admisión.
3. Ensayar interrupciones inyectadas tras drenar y tras parar, y un arranque fallido con credenciales ausentes. Recuperar la versión anterior sobre la misma base y releer el dato confirmado.
4. Admitir y revisar una nueva alerta en la candidata; regresar a la ejecutable anterior y comparar eventos, revisión y auditoría. La reversión cambia únicamente el proceso; no aplica una copia. La matriz comprueba además que no reaparecen eventos vencidos.
5. Simular un esquema futuro en la base descartable. El selector debe rechazar antes de arrancar y dejar cerrada la admisión.

La barrera no es duradera frente a la muerte del controlador. Esta evidencia cubre fallos inducidos y tráfico controlado, no escrituras externas, migraciones de DDL, apagado eléctrico ni recuperación de una instalación persistente. El agotamiento del drenaje falla cerrado; para promover un par a un protocolo operativo habrá que acordar la barrera durable, monitoreo, semántica y evidencia para cada migración.

Resultado en macOS ARM64, Python 3.12.15: `18f1cc2` frente a `6c64a54`, ambos `0.1.0a1`, OpenAPI y DDL iguales y SQLite v1. Se rechazó el intento nuevo, se detectó el drenaje vencido, se recuperaron los tres fallos y quedaron dos eventos, una revisión y su auditoría tras el rollback. El esquema futuro se rechazó antes de abrir el candidato.
