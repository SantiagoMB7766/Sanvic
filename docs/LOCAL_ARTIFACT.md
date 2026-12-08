# Artefacto reproducible interno

Este comando toma un commit local ya revisado y genera un ZIP de código fuente, no un instalador autónomo. El ZIP no contiene `.git`, binarios, pesos, `node_modules`, bases, credenciales ni datos de pruebas previas. La lista positiva admite los árboles de código de Sanvic y frontend y solo la documentación y locks necesarios. Utiliza Python 3.12 y Git; no usa la red.

```bash
python3.12 tools/local_artifact.py build --ref "$SHA_CODIGO" --output "$ZIP_NUEVO"
python3.12 tools/local_artifact.py verify --artifact "$ZIP_NUEVO" --sha256 "$SHA_ZIP_APROBADO"
```

Repetir `build` sobre el mismo commit da los mismos bytes. `verify` comprueba la huella aprobada externamente, nombres permitidos, archivos regulares, ausencia de duplicados y colisiones en volúmenes sensibles o insensibles a mayúsculas, y huella de cada miembro. También regenera el SBOM y comprueba la coherencia de los metadatos. No extrae ni ejecuta contenido. Generar el hash de un archivo de procedencia desconocida no autentica su origen.

El `MANIFEST.json` registra versión, commit, requisitos de Python/Node y cada archivo. `SBOM.cdx.json` (CycloneDX 1.5) enumera **los candidatos de los locks**, incluidos desarrollo, marcadores de Python y plataformas opcionales. En npm, una entrada empaquetada por otra apunta al paquete contenedor si no tiene digest propio. El inventario recoge licencias que constan en el lock npm y conserva los avisos del proyecto; ni certifica una instalación concreta ni resuelve la licencia del código propio o de las ruedas Python.

El [inventario complementario y propuesta de firma](DISTRIBUTION_INVENTORY.md) documentan componentes observados y revisiones pendientes para distribuir.

La instalación operativa sigue [la guía local](LOCAL_OPS.md) con Python 3.12 y la versión de Node declarada, ruedas y paquetes instalados desde sus respectivos locks. El ZIP no incorpora sus dependencias binarias ni garantiza instalación offline por sí solo. Usa una carpeta de código separada de `--state-dir`. Para desinstalar el código, detén los servicios y retira el checkout/ZIP que hayas creado; el estado (configuración, claves locales y SQLite) se conserva por separado. Los tamaños recomendados para despliegue y la redistribución continúan pendientes de validación.

Para evaluar una futura actualización de backend:

```bash
python3.12 tools/local_artifact.py compare \
  --reference "$ZIP_INSTALADO" --reference-sha256 "$SHA_INSTALADO" \
  --candidate "$ZIP_CANDIDATO" --candidate-sha256 "$SHA_CANDIDATO"
```

La comparación verifica ambos archivos y señala cambios de dependencias, contrato del frontend y fuentes de persistencia. Para preparar el candidato verificado en otra ubicación, descarga de forma explícita los wheels del lock para la plataforma (sin ejecutar el candidato), y genera la referencia OpenAPI **del checkout actual aprobado**:

```bash
python3.12 -m pip download --only-binary=:all: --require-hashes \
  -r requirements-dev.lock --dest "$WHEELS"
python3.12 frontend/scripts/openapi.py | python3.12 -c \
  'import hashlib,json,sys; print(hashlib.sha256((json.dumps(json.load(sys.stdin),sort_keys=True,indent=2,allow_nan=False)+"\n").encode()).hexdigest())'
python3.12 tools/local_artifact.py stage-backend --artifact "$ZIP_CANDIDATO" \
  --sha256 "$SHA_CANDIDATO" --wheelhouse "$WHEELS" --destination "$STAGING_NUEVO" \
  --openapi-sha256 "$SHA_OPENAPI_APROBADO"
```

`stage-backend` crea el venv desde el wheelhouse local (`--no-index`), comprueba el lock y `pip check` y ejecuta el exportador OpenAPI del candidato ya autorizado por huella. El staging ejecuta código de confianza y no es una frontera de aislamiento de red o del sistema operativo. Comprueba además el arranque ASGI y salud sin sockets, integridad y esquema de una SQLite sintética nueva. Requiere espacio para el venv y todas las dependencias del lock. No abre SQLite persistente. Solo un staging correcto escribe `PREPARED.json`; los intentos fallidos no se reutilizan automáticamente.

El resultado conserva `backend_activation_approved: false`: ni la igualdad del OpenAPI ni un staging correcto demuestran compatibilidad semántica. En [#103](https://github.com/SantiagoMB7766/Sanvic/issues/103) queda pendiente acordar pruebas de lectura/escritura/retención en ambos sentidos sobre copia desechable y el protocolo de activación. Un rollback seguro cambiaría únicamente el entorno ejecutable mientras ambas versiones entiendan los datos escritos; no restauraría una base anterior.
