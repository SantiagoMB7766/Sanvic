# 0031 · Cifrado autenticado de copias locales (propuesta)

**Estado:** alternativa `age` v1 aprobada por Miguel y Santiago el 8 de diciembre de 2026, según comunicación expresa de Miguel ([#93](https://github.com/SantiagoMB7766/Sanvic/issues/93)). Se autoriza la implementación y validación sintética local. Esta ADR no entrega cifrado ni autoriza su activación definitiva.

## Alternativas y recomendación

| Opción | Ventaja | Coste |
|---|---|---|
| [age v1](https://age-encryption.org/v1), CLI oficial [v1.4.0](https://github.com/FiloSottile/age/releases/tag/v1.4.0), BSD-3-Clause | Formato interoperable; destinatarios múltiples X25519; cifrado de flujo ChaCha20-Poly1305 que autentica bloques y su final. Rotar destinatarios no requiere diseñar un formato criptográfico. | Un binario externo por plataforma que debe fijarse, autenticarse y probarse. Sin capacidad de recuperar una clave privada perdida. |
| libsodium `crypto_secretstream_xchacha20poly1305` con bindings mantenidos | Flujo autenticado de memoria acotada y marca final; evita invocar un binario externo. | Haría falta definir y mantener envoltura de claves, destinatarios múltiples, negociación de formato y recuperación. |
| AEAD de archivo completo con `cryptography` | API consolidada y mantenida. | La implementación simple necesita memoria proporcional al tamaño; una propia por bloques añade un protocolo que habría que auditar. |

Recomendación: **age CLI oficial** con dos destinatarios X25519 distintos y licencia verificada. Antes de introducirla, fijar un binario por cada plataforma aprobada, verificar las huellas contra la procedencia oficial aprobada y comprobar actualización y vulnerabilidades de la versión elegida. No invocar plugins, proveedores remotos o identidades dinámicas; no descargar ni instalar age automáticamente.

## Formato y operaciones

- Extensión `.sqlite3.age`; bytes según age v1, sin envoltura criptográfica propia. Dentro, un TAR sin compresión y sin entradas especiales con exactamente `snapshot.sqlite3` y `manifest.json`. `manifest.json` identifica `sanvic-backup-encrypted`, formato interno `1`, fecha UTC, tamaño, SHA-256, identificador y esquema SQLite, y destinatarios por huella del identificador público. Nombres, tamaños, duplicados y número de entradas se validan durante la lectura; nunca se extraen rutas de un archive ni se siguen enlaces.
- La fecha de retención, tamaño de ciphertext y el estado de inventario se pueden registrar fuera del cifrado. Son datos operativos no autenticados hasta contrastar el manifiesto interno. Etiquetas, conteos, esquema y nombre de origen no se exponen fuera. No se toma una decisión de borrado irreversible a partir de un sidecar inconsistente.
- Generar la instantánea mediante el procedimiento SQLite existente. Cifrar primero a un temporal privado, comprobar éxito de `age`, sincronizar y publicar sin reemplazo. Para verificar o restaurar, descifrar en staging privado `0700` con archivos `0600`; no publicar nada hasta validar EOF autenticado, manifiesto, SHA-256, esquema, integridad SQLite y retención. Clave incorrecta, truncamiento, manipulación e incompatibilidad conservan tanto el destino como las credenciales.
- Mantener los límites de número y antigüedad. La cuota cuenta bytes observados de ciphertext, sidecars y archivos inválidos del almacén; staging tiene un presupuesto separado explícito de disco y bytes. No descomprimir contenido, limitar tamaño por miembro y total, excluir ejecuciones simultáneas mediante el bloqueo existente. Un fallo conserva la copia anterior. No prometer borrado físico de temporales o copias claras.
- Migración opt-in: crear un ciphertext por cada copia clara seleccionada, verificarlo y ensayar una restauración con la identidad de recuperación antes de retirar la copia clara. Conservación y retirada son decisiones separadas y auditables. No combinar migración y eliminación en la primera ejecución.

## Claves y aprobación

Generar identidades con `age-keygen` en un entorno autorizado. Mantener la operativa fuera del estado y del almacén, con propietario y permisos `0600`; usar únicamente su ruta de fichero al descifrar. Guardar la identidad de recuperación offline en custodia separada, con una segunda copia cifrada en ubicación independiente y prueba periódica de recuperación sobre datos sintéticos. Registrar huellas **públicas**, no material privado. Los backups no incluyen identidades, tokens ni credenciales. stderr del binario no se coloca en informes ni en GitHub; los errores son códigos acotados.

La rotación modifica los dos destinatarios de copias nuevas y conserva las identidades antiguas offline hasta abandonar o migrar sus copias. Un compromiso exige rotación y revisión de copias históricas: volver a cifrar no revoca archivos anteriores que ya se copiaron. Si se pierden las dos identidades válidas, la copia es irrecuperable.

**Antes de la activación definitiva:** concretar responsables de custodia, ubicaciones, inventario de claves y copias, rotación y retirada, metadatos externos aceptables y política de cuota. Simular pérdida de la identidad operativa, recuperación alternativa y lectura de copias vigentes. Validar clave errónea, truncado/manipulación, sobrecuota e interrupción, restauración y limpieza en las plataformas aprobadas. SQLite activa y temporales de trabajo no quedan cifrados por esta decisión.
