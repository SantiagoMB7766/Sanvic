# Propuesta operativa de copias cifradas y CI (#93, #82)

**Pendiente de aprobación operativa.** El laboratorio no designa custodios ni habilita almacenamiento persistente.

| Tema | Propuesta | Decisión pendiente |
|---|---|---|
| Custodia | Separar rol operativo y recuperación; segunda copia de recuperación protegida y en otro dominio de fallo. Identidades privadas fuera de checkout, instancia, logs, argumentos con valores secretos y copias. | Personas, ubicaciones, sustitución y método de acceso. |
| Recuperación | Registrar huellas públicas, rangos de copias, pruebas y retiro; verificar y restaurar en un destino aislado. Si la identidad operativa se pierde, usar la alternativa. La pérdida de ambas identidades válidas es irreversible. | Frecuencia del simulacro, objetivo de recuperación, almacenamiento y responsables. |
| Rotación y retirada | Copias nuevas usan destinatarios nuevos. Conservar lectura de las históricas hasta que caduquen o se migren con verificación y simulacro. La migración no borra el original. Si hubo exposición, cambiar destinatarios no revoca ciphertext ya copiado. | Conservación, custodia de históricas y autorización explícita de retirada. |
| Cuota | Contar almacenes y reservar espacio de staging, avisar antes del límite y rechazar la nueva copia si falta espacio. No retirar copias al alcanzarlo. | Presupuesto, retención y criterio de excepción. |
| Conservación | Revisar el aviso de `age` sobre X25519 y elegir un perfil de largo plazo antes de activarlo. | Perfil y plataformas autorizados. |

## Superficie en claro

`TemporaryFile` elimina el nombre del TAR en macOS/Linux; el proceso pasa el descriptor y lo cierra al terminar. No implica cifrado de bloques ni borrado forense. Quedan en claro SQLite activa, journals auxiliares, snapshots privados requeridos por SQLite, la salida de restauración y las copias anteriores; se han de considerar swap y snapshots del volumen. En un `SIGKILL` puede quedar un snapshot nombrado en staging privado hasta el siguiente comando. Recomendar volumen cifrado para el laboratorio, almacenamiento acotado y política separada para temporales y copias claras. El inventario deja visibles fecha, tamaño, estado y nombre generado, sin etiquetas ni cuerpos. `age` verifica integridad del ciphertext, no autoría.

## CI propuesto; no habilitado

Coordinar en [#82](https://github.com/SantiagoMB7766/Sanvic/issues/82) un job separado, sin alterar los checks requeridos, permisos mínimos y acciones por SHA. Seleccionar explícitamente plataforma y versión (p. ej. Linux ARM64 y v1.4.0); usar URL oficial fija y digest previamente aprobado de GitHub Releases (en [la guía](AGE_BACKUP_LAB.md)), y validar la prueba Sigsum bajo una política de claves aprobada antes de incorporar la descarga al workflow. Rechazar cualquier discrepancia antes de extraer solo `age` y `age-keygen`. Preparar wheels desde lock, aprovisionar identidades efímeras en `0700/0600`, no subir temporales ni archivos de clave. Pasar `SANVIC_TEST_AGE` y `SANVIC_TEST_AGE_SHA256` y fallar si el ensayo criptográfico se omite. Mantener el chequeo de dependencias y no usar secretos de GitHub. Este procedimiento no cambia triggers ni requiere publicar artefactos.
