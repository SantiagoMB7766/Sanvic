# 0028 · Copias y restauración de SQLite sintético

La [issue #85](https://github.com/SantiagoMB7766/Sanvic/issues/85) añade a `sanvic.local_ops` copias consistentes de la base sintética. Se usa `sqlite3.Connection.backup()` en lugar de copiar el archivo: el backend mantiene conexiones y una copia directa podría leer páginas a medio escribir. La instantánea se valida con `quick_check`, SHA-256, metadatos y conteos antes de publicarse.

Cada copia vive en un directorio privado `0700` con archivo `0600` y un JSON de metadatos separado. No se incluyen credenciales, tokens ni rutas de servicios. La retención combina número de copias, antigüedad y cuota; la creación planifica los borrados antes de escribir y solo los aplica si la nueva copia se publica completa.

La restauración exige los servicios detenidos. Valida la copia, la copia a un temporal privado, aplica migraciones, purga registros fuera de la retención y verifica de nuevo antes de `os.replace`. Así una restauración fallida no destruye una base existente y no reincorpora eventos caducados. Sin `--replace` nunca se sobrescribe un destino.

Los backups son de datos sintéticos locales. No se declara borrado físico irreversible: el sistema operativo, el SSD y las copias externas pueden conservar bytes. Límites y comandos en [Operación local](../LOCAL_OPS.md).
