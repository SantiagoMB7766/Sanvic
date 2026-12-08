# Copias `age` v1 en laboratorio sintético (#93)

La [propuesta operativa y de CI](AGE_OPERATING_POLICY.md) detalla custodia, exposición en claro y alcance del ensayo.

Operación explícita: añade un almacén independiente (`encrypted-backups/`, `0700`) sin cambiar `backup`, `backups` o `restore` de texto claro. El acuerdo permite ensayo local; la adopción requiere política de custodia y revisión de plataformas. **SQLite activa y los temporales de trabajo siguen en claro.** Los archivos publicados llevan formato `age` v1 y contienen un TAR USTAR sin compresión con dos miembros regulares: manifiesto interno v1 y SQLite. Se valida el fin autenticado antes de publicar y se vuelve a aplicar la retención de eventos al restaurar. `age` autentica el ciphertext, no identifica a su autor: quien conoce destinatarios públicos puede cifrar otro archivo válido.

Preparar el ejecutable oficial [age 1.4.0](https://github.com/FiloSottile/age/releases/tag/v1.4.0) en un directorio externo. Verificar el paquete por una referencia oficial de confianza y obtener `age_sha` de ese binario aprobado. Los paquetes ensayados coinciden con los SHA-256 de GitHub Releases:

- macOS ARM64: `4df1e454ac5385da12332df159e74c1c834cd59aac80dc084d0dcac3a9ce4876`.
- Linux ARM64: `2d6f8a8c3eb30f365103993601a71fce71e57eeccf6a4c43c42192f899eab436`.

No se verificó la prueba de transparencia Sigsum. X25519 se usa exclusivamente en este perfil sintético; upstream marca ese perfil como legado respecto a amenazas poscuánticas. La elección para conservación real debe revisarse antes de activar.

Con una **instancia sintética desechable** ya preparada, `state` indica su directorio y `tools` la carpeta verificada:

```bash
set +x
umask 077
keys=$(mktemp -d)
recover=$(mktemp -d)
age_sha=$(shasum -a 256 "$tools/age" | cut -d' ' -f1)
"$tools/age-keygen" -pq=false -o "$keys/operational" 2>/dev/null
"$tools/age-keygen" -pq=false -o "$keys/recovery" 2>/dev/null
operational=$("$tools/age-keygen" -y "$keys/operational")
recovery=$("$tools/age-keygen" -y "$keys/recovery")
encrypted() {
  python3.12 -m sanvic.local_ops.encrypted_backup --state-dir "$state" \
    --age "$tools/age" --age-sha256 "$age_sha" "$@"
}
name=$(encrypted create --recipient "$operational" "$recovery" |
  python3.12 -c 'import json,sys; print(json.load(sys.stdin)["name"])')
encrypted list
encrypted verify "$name" --identity "$keys/operational"
python3.12 -m sanvic.local_ops --state-dir "$state" stop
encrypted restore "$name" --identity "$keys/recovery" --to "$recover/synthetic.sqlite3"
```

Para una migración voluntaria usa `encrypted migrate "$clear_backup_name" --recipient "$operational" "$recovery"` y verifica el nuevo archivo con la identidad de recuperación. Se conserva el original, y se conserva la fecha de la copia en el inventario del cifrado. Para rotar, genera un par nuevo y usa sus destinatarios en copias futuras; conserva identidades anteriores mientras existan sus copias. Restaurar requiere servicios detenidos, ruta nueva aislada y ausencia de sidecars; nunca sustituye una base de instancia.

El inventario indica bytes de ciphertext, archivos inválidos y vencimiento de copias sin descifrar; fecha y tamaño externos son metadatos de operación sin autenticidad propia. La verificación contrasta la fecha del nombre con el manifiesto descifrado. Al crear copias cifradas se cuentan ambos almacenes: si la cuota o el máximo de copias se alcanza, se rechaza la creación y se conservan las anteriores. La operación de copia clara mantiene su política independiente. El prototipo no retira copias automáticamente. Limita bytes y tiempo de `age`, limpia staging privado al fallar, y al siguiente uso retira solo sus directorios de staging marcados si hubo una terminación abrupta. Esto no es borrado físico. Quedan por concretar custodios, ubicaciones, revocación, retirada, metadatos admitidos, cuota definitiva y requisitos por plataforma.

Resultado: 23 pruebas dirigidas en macOS ARM64 y 23 en Linux ARM64 (contenedor sin red, dependencias fijadas). Incluyen pérdida de la identidad operativa y recuperación con la alternativa, rotación conservando la lectura de la copia anterior, purga del evento caducado al restaurar, migración clara no destructiva, truncado, manipulación, clave incorrecta, nombre con fecha alterada, cuota y limpieza de staging.

```bash
SANVIC_TEST_AGE="$tools/age" SANVIC_TEST_AGE_SHA256="$age_sha" \
  python -m pytest -q tests/test_encrypted_backup.py tests/test_local_ops_backup.py
```
