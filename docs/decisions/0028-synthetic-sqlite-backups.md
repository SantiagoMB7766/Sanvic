# 0028 · Copias y restauración de SQLite sintético

La [issue #85](https://github.com/SantiagoMB7766/Sanvic/issues/85) añade a `sanvic.local_ops` copias consistentes de la base sintética. Se usa `sqlite3.Connection.backup()` en lugar de copiar el archivo: el backend mantiene conexiones y una copia directa podría leer páginas a medio escribir. La instantánea se valida con `quick_check`, SHA-256, metadatos y conteos antes de publicarse.

Cada copia vive en un directorio privado `0700` con archivo `0600` y un JSON de metadatos separado. No se incluyen credenciales, tokens ni rutas de servicios. La retención combina número de copias, antigüedad y cuota; la creación planifica los borrados antes de escribir y solo los aplica si la nueva copia se publica completa.

La restauración conserva el bloqueo de servicios, valida y migra en un temporal, purga caducados, sincroniza el archivo y publica atómicamente. `os.link` garantiza que la publicación de un destino nuevo no sobrescriba archivos; `os.replace` se reserva para la base gestionada. No se toca un destino con archivos auxiliares SQLite. Se sincroniza el directorio tras publicar; un fallo del disco al sincronizar puede dejar un archivo ya visible cuya durabilidad no se pudo confirmar.

Los backups son de datos sintéticos locales. No se declara borrado físico irreversible: el sistema operativo, el SSD y las copias externas pueden conservar bytes. Límites y comandos en [Operación local](../LOCAL_OPS.md).
