# Inventario y autenticidad de artefactos internos (#58)

La [revisión de ruedas](PYTHON_WHEEL_LICENSES.md) distingue evidencia por SHA-256, declaración y obligaciones. El inventario complementario enlaza esa evidencia al candidato exacto del lock, no a todas las ruedas de una versión.

El [ZIP reproducible](LOCAL_ARTIFACT.md) sigue excluyendo dependencias binarias, pesos, datos, credenciales y bases. Su SBOM enumera candidatos de los locks. Este inventario complementario añade dependencias Python observadas y componentes sujetos a revisión; no cambia el verificador de ZIP v1 ni concede licencia.

```bash
# En el entorno bloqueado ya validado, desde la raíz:
python -m tools.distribution_inventory > reports/distribution-inventory.json
```

| Componente | Evidencia actual | Para distribución |
|---|---|---|
| Código Sanvic | Commit, manifest y avisos. | Acordar titularidad y licencia propia antes de publicar, incluido el contenido de documentación. |
| Python y npm | Locks con hashes, SBOM, expresiones SPDX cuando constan en metadatos Python, nombres de licencia en npm cuando disponibles. | Obtener avisos y licencias efectivos de cada artefacto seleccionado; revisar entradas sin declaración, paquetes bundled, `license-expression`, OpenCV/FFmpeg, NumPy/BLAS y dependencias nativas por plataforma. Los metadatos no sustituyen esa revisión. |
| Binarios | Versiones del runtime, snapshots de plataforma por separado. `age` es herramienta externa BSD-3-Clause; no incluida. | Revisar dependencias transitivas nativas, licencias y avisos de Node, Python, Chromium si se ofrece y `age`. Validar hashes, procedencia y actualizaciones por plataforma. |
| Modelos/pesos | [Avisos](../THIRD_PARTY_NOTICES.md) y hashes documentados de YOLOX-S y NanoDet-m, con declaración de Apache-2.0 en el directorio exacto de OpenCV Zoo y atribuciones conservadas. | Confirmar licencia y cadena de procedencia del artefacto distribuible; no incluir pesos privados o candidatos nuevos por analogía. |
| Datos | La demo genera ejemplos; no incluye medios externos. | Inventario y autorización por origen, archivo, licencia, finalidad y condiciones antes de distribuir un corpus; un manifiesto de hashes no acredita derechos. |

## Propuesta interna: firma separada de SHA-256

El SHA-256 detecta que unos bytes difieren de una referencia; una firma autentica el documento de referencia ante quien posee la clave pública aprobada. Propuesta: `ssh-keygen -Y` de OpenSSH, espacio de nombres propio, y firma sobre un documento canónico con versión de formato, SHAs del commit, ZIP, manifiesto y SBOM, plataforma y variante. Publicar ZIP, documento y firma por el canal interno elegido. Aprobar huellas de claves públicas por un canal independiente y distribuir `allowed_signers` con un procedimiento de revocación y sustitución. La clave privada permanece fuera del checkout y del almacenamiento de artefactos; el prototipo no define custodio real.

```bash
# Con un documento de huellas ya generado y una clave de prueba externa:
ssh-keygen -Y sign -f "$identity" -n sanvic-artifact-v1 "$statement"
ssh-keygen -Y verify -f "$allowed_signers" -I sanvic-internal -n sanvic-artifact-v1 \
  -s "$statement.sig" < "$statement"
# Después, cotejar el commit, la plataforma y cada hash con los bytes recibidos.
```

Los verificadores deben rechazar firma ausente, huella no aprobada, plataforma discrepante, revocación y bytes alterados. Conservar evidencia de quién aprobó cada fingerprint y cuándo. Propuesta de canal inicial: intercambio interno con acceso explícito y registro, sin releases públicas. macOS ARM64 y Linux son plataformas de ensayo local; la matriz de plataformas soportadas, el canal definitivo, la respuesta a fallos, el mantenimiento, las licencias y la redistribución siguen pendientes.
