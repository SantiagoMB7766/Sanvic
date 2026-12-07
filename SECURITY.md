# Seguridad

Prototipo experimental; no desplegar en vigilancia real sin validar requisitos técnicos, de seguridad y legales.

Nunca incluir grabaciones, datos personales, credenciales, URL privadas, secretos ni modelos no autorizados en commits, issues o artefactos. Gitignore no protege archivos ya versionados. Revocar inmediatamente cualquier credencial filtrada. Informar vulnerabilidades por el mecanismo privado de GitHub si está habilitado o por un canal privado acordado con los responsables.

Configurar 2FA, reglas de main, PR obligatoria sin aprobación humana mínima, checks obligatorios con rama actualizada, bloqueo de force push y eliminación de main, secret scanning, push protection y permisos mínimos de Actions. No se afirma que las opciones administrativas estén activadas hasta verificarlas.

## Controles del repositorio

Verificado el 6 de diciembre de 2026 mediante lectura del ruleset `Protect main` (28872251): activo sobre la rama por defecto, PR obligatoria sin mínimo de aprobaciones humanas, resolución de conversaciones, checks `test (3.11)` y `test (3.12)` con base actualizada, bloqueo de borrado y force push, sin actores con bypass. El endpoint de protección clásica devuelve 403 a la integración disponible; la verificación anterior corresponde al ruleset, no a ese endpoint. No se ha verificado 2FA de colaboradores, secret scanning ni push protection.

El workflow crea un entorno virtual aislado y ejecuta pruebas, CLI sintética, Ruff para errores de sintaxis/variables/importaciones (E9/F) y pip-audit estricto, con permisos `contents: read`, sin persistencia de credenciales, Actions fijadas por SHA y límite de 10 minutos por job. Los controles se ejecutan dentro de los dos checks ya exigidos por el ruleset, sin crear un check adicional que pudiera quedar fuera de la protección. No se usa `continue-on-error` ni una lista de vulnerabilidades ignoradas.

## Comprobaciones locales

Instalar las herramientas opcionales en un entorno virtual limpio:

```bash
python -m pip install --require-hashes --only-binary=:all: -r requirements-dev.lock
python -m pip install --no-build-isolation --no-deps -e '.[test,quality,backend]'
python -m pip check
python -m ruff check sanvic tests
mkdir -p reports
python -m pip freeze --all --exclude sanvic-edge > reports/audit-requirements.txt
python -m pip_audit --strict --no-deps --progress-spinner off -r reports/audit-requirements.txt
python -m pytest -q
python -m sanvic.cli --seconds 12
```

Ruff 0.17.6 (MIT) y pip-audit 2.10.1 (Apache-2.0) no forman parte del motor instalado normalmente. `requirements-dev.lock` fija versiones y hashes, incluidas las transitivas y las herramientas de construcción. No se resuelven dependencias nuevas al instalar el código local en modo editable. CI conserva los checks Linux 3.11/3.12 y añade una única configuración macOS 3.12 sin cámara ni descarga de pesos.

El backend de construcción y el extra `quality` exigen `setuptools>=84.1.0`; el extra también exige `pip>=26.2`. Los ensayos de CI detectaron vulnerabilidades conocidas en setuptools 79.0.1 del runner Python 3.11 y en pip 25.0.1 sembrado por el entorno virtual Python 3.12. El lock instala las versiones fijadas antes de construir el paquete local, sin excluir estas herramientas de la auditoría.

En PowerShell, crear `reports` con `New-Item -ItemType Directory -Force reports`; ejecutar los comandos con el Python del entorno virtual.

pip-audit consulta una base externa de vulnerabilidades conocidas: requiere red en desarrollo/CI. Se genera un manifiesto con `pip freeze --all` que incluye herramientas, pip y todas las dependencias transitivas instaladas. Solo se excluye `sanvic-edge`, el código fuente local comprobado con lint y pruebas. `--no-deps` audita esas versiones exactas ya instaladas, sin resolver otras; no se omiten las transitivas del manifiesto. Usar un entorno limpio sin otras instalaciones editables. En pip-audit 2.10.1, combinar `--strict` con `--skip-editable` falla también con Sanvic editable; por eso se usa un manifiesto completo explícito, sin rebajar el modo estricto.

Una consulta fallida o colección incompleta no es una auditoría aprobada. El resultado depende del entorno y de la fecha; no demuestra ausencia de vulnerabilidades desconocidas ni cubre por sí solo todos los componentes nativos de OpenCV/FFmpeg.

Mantener los SHA verificados al revisar Dependabot. Los saltos mayores de Actions y OpenCV requieren revisión de compatibilidad; un pase de pruebas básicas no basta para integrarlos. La ejecución del motor sigue siendo local, sin consultas al auditor.

La migración explícita de Actions se completó el 6 de diciembre de 2026: checkout 7.0.1 (`3d3c42e5aac5ba805825da76410c181273ba90b1`, PR #28) y setup-python 7.1.0 (`6d4fd22b20465ccc0f7354476588e8df7c9ca0e0`, PR #29) declaran Node 24. Se revisaron sus action.yml/README en esos SHA: `persist-credentials:false` y `python-version` siguen admitidos; no se usa el input retirado `pip-install`, mirrors ni los eventos privilegiados afectados por el nuevo bloqueo de fork checkout. No se habilita `allow-unsafe-pr-checkout`. El CI conjunto 47699608308 y el CI posterior de main 47699817622 aprobaron los checks Python 3.11/3.12 en el runner hospedado. No se ha comprobado compatibilidad con runners autogestionados antiguos.

Pendientes: análisis estático de seguridad adicional, búsqueda de secretos (Gitleaks y configuración de GitHub), comprobación de tipos con mypy y matriz de compatibilidad Windows/modelos. No se presentan como controles activos.

La revisión transversal de código del 6 de diciembre de 2026 corrigió también la escritura de métricas de CLI/benchmark: se usa salida temporal exclusiva y se rechazan destinos existentes antes del trabajo de captura/benchmark. Métricas y exports de CLI se preparan antes de publicar y solo se anuncian tras construir y serializar un resultado completo. Los errores de procesamiento/serialización eliminan temporales sin publicar esos resultados. No hay transacción atómica entre varios destinos ante una carrera o fallo de E/S en la publicación, ni garantía de durabilidad eléctrica. Requiere enlaces duros en el sistema de archivos. Pruebas y alcance en [REVISION_001.md](docs/REVISION_001.md); esa revisión no sustituye los controles pendientes anteriores.

La revisión del 7 de diciembre añade el rechazo previo de destinos que son enlaces simbólicos colgantes, valida fuente/duración y reserva el export antes del parser neuronal. Un fallo de cierre de preview ya no evita detener el perfil de memoria propio ni oculta un error de procesamiento anterior. `PredictionWriter` valida metadata antes de escribir un manifiesto que el lector estricto rechazaría. Alcance y límites en [REVISION_002.md](docs/REVISION_002.md); no cambia los controles administrativos pendientes.

## Backend sintético local

El [backend](docs/BACKEND.md) usa un proceso en loopback, tokens opacos con verificadores y permisos separados para ingesta, lectura, revisión, auditoría y borrado. Los cuerpos JSON y la paginación están acotados, y los parámetros de las operaciones SQLite se enlazan mediante el driver. Las pruebas ejercitan entradas malformadas, permisos, rollback, concurrencia, retención y fallos de almacenamiento sin divulgar el contenido original en los errores. El control de permisos depende del proceso y su configuración local; el borrado se verifica a nivel lógico y no afecta a copias externas.

## Modelos locales

El detector opcional admite los exports ONNX exactos documentados de YOLOX-S y NanoDet FP32, con selección explícita `--detector nanodet` para el segundo. Comprueba tamaño exacto y SHA-256, con lectura acotada, y entrega al parser los mismos bytes verificados. No descarga archivos, no utiliza pickle/Torch y se mantiene desactivado sin `--model`. NanoDet exige OpenCV >=4.10 y nombres/formas de sus seis salidas. La verificación de integridad no sustituye la confianza en el proveedor ni garantiza ausencia de vulnerabilidades de OpenCV. No modificar la lista de integridad para aceptar archivos desconocidos.

Los resultados son clases/cajas/scores sin identidad ni puntuación de peligrosidad. Los metadatos tienen límites independientes de los JPEG. Los tests normales no descargan pesos; las pruebas de modelos reales requieren sus archivos locales explícitos y se omiten de forma declarada si faltan. Ver [DETECTORES.md](docs/DETECTORES.md), [NANODET.md](docs/NANODET.md) y [avisos de terceros](THIRD_PARTY_NOTICES.md).

El comparador de modelos ejecuta procesos nuevos sin shell, con timeout300s y presupuesto explícito de forwards (incluye warmup). El directorio debe ser nuevo y solo anuncia comparación completa tras validar exports, referencias, admisiones y consistencia entre repeticiones. Un fallo puede dejar workers completos para diagnóstico, sin informe global de éxito. Estos límites no son un sandbox de código nativo ni un tope de RSS; los tiempos CPU y RSS no miden energía.

## Datasets de evaluación

El lector JSONL limita bytes por línea antes del parser y valida tipo, orden, clases, geometría, duplicados, números finitos y cierre del archivo. No ejecuta contenido ni sigue enlaces presentes en metadatos. Los errores no incluyen las anotaciones crudas. Los exports completos requieren una ruta nueva y se publican sin reemplazar archivos existentes; ante un fallo manejado se elimina el temporal. Se necesitan enlaces duros en el sistema de archivos. Los datos JSONL se ignoran por defecto en git, salvo los dos ejemplos matemáticos públicos. Usar IDs técnicos de grabación, sin datos personales.

El lector de informes por sesión reutiliza el parser acotado y rechaza schemas/órdenes/ratios/conteos/coberturas/footers inconsistentes. El comparador exige iguales parámetros, partición, sesiones, soportes anotados y hash de referencia; sus archivos se publican tras validar ambas entradas. Los hashes no autentican autores ni certifican anotaciones, vocabularios o separación entre ajuste y test. No se calculan significación o riesgo personal. Un sink de API recibe filas provisionales hasta un retorno correcto; la CLI evita publicar parciales ante errores de validación. Cada salida se publica de forma exclusiva; no hay una transacción atómica entre dos destinos ante fallos de E/S.

Corregido un fallo de integridad de esa API: el manifest público era el mismo diccionario usado para validar filas posteriores. Mutarlo podía cambiar los umbrales del contrato o invalidar datos correctos. Ahora el lector conserva los parámetros planos en privado y devuelve una copia de consulta, con regresiones de ambos casos. Esto protege el uso normal de la API; no es una frontera frente a código malicioso con acceso al proceso.

El corpus de validación comprueba IDs únicos, grupos disjuntos y ausencia de flujos de timestamps/píxeles exactamente duplicados. No certifica independencia de escenas relacionadas ni detecta toda transformación/regrabación. Los tests del lector y la auditoría de dependencias no sustituyen los scanners administrativos pendientes.
