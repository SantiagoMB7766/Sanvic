# Sanvic — Alpha 0.1

Proyecto experimental de inteligencia visual contextual para seguridad, con procesamiento local, supervisión humana y optimización de recursos. También sirve de base de investigación para el TFG de Matemáticas e Ingeniería de Software.

## Estado actual
Motor de vídeo sintético, webcam y archivos locales; detección de cambios visuales, muestreo adaptativo, búfer acotado, agrupación incremental en episodios temporales y evaluación matemática de intervalos con emparejamiento de cardinalidad máxima. No hay todavía un modelo neuronal ni detección semántica de incidentes. No utilizar en vigilancia operativa.

## Instalación (Windows PowerShell)
```powershell
git clone https://github.com/SantiagoMB7766/Sanvic.git
cd Sanvic
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m sanvic.cli --seconds 24
```
Webcam opcional y autorizada:
```powershell
.\.venv\Scripts\python.exe -m sanvic.cli --source webcam --preview --seconds 60
```
Q cierra la vista previa. En Linux/macOS usar python3 y .venv/bin/python. No hay conexiones de red durante la ejecución.

## Colaboración
Ambos socios y sus agentes de IA pueden integrar sus propios cambios sin esperar una aprobación humana, siempre que los checks obligatorios pasen y la rama esté actualizada. Las revisiones humanas son opcionales; no se simulan aprobaciones ni se eluden protecciones.

Antes de editar, leer [AGENTS.md](AGENTS.md), consultar `main`, issues abiertas, PR y ramas activas. Anunciar en la issue qué archivos o módulo se van a modificar, quién lo trabaja y la rama elegida. Si ya hay trabajo activo que se solapa, elegir otra tarea o coordinar explícitamente. Las issues son un registro de coordinación, no un bloqueo atómico.

Trabajar en ramas cortas e independientes, abrir PR, documentar cambios y pruebas, comprobar CI y volver a verificar el estado de `main` antes de fusionar. Nunca escribir directamente en `main`, usar force push ni sobrescribir cambios ajenos. Ante conflictos, resolver conservando ambos trabajos y repetir pruebas; si no es posible con seguridad, dejar la PR abierta y avisar.

Actualizar README cuando cambie el estado del proyecto, CHANGELOG para cambios y docs para experimentos. Ningún agente debe asumir que otra IA conoce conversaciones privadas. Al terminar, registrar en la issue el commit/PR, resultados, limitaciones y siguiente paso. Ver [protocolo de colaboración](docs/COLABORACION.md).

## Arquitectura
- sanvic/sources.py: fuentes y liberación de captura.
- sanvic/engine.py: análisis básico y muestreo adaptativo.
- sanvic/buffer.py: búfer por edad, bytes e ítems.
- sanvic/benchmark.py: benchmark sintético reproducible en procesos aislados; ver [metodología](docs/BENCHMARK.md).
- sanvic/evaluation.py: métricas temporales por evento, sin perder aciertos por una asignación voraz.
- sanvic/episodes.py: episodios de cambio visual con cortes por huecos de captura, sin clasificar acciones.
- tests/: pruebas automatizadas.
- docs/: investigación, experimentos y roadmap.

La detección básica inspecciona todos los fotogramas. El búfer guarda JPEG reducidos en RAM, no el vídeo original. Los resultados de payload no representan RSS ni energía. Las métricas temporales no validan todavía precisión semántica.

El preprocesado conserva la proporción dentro de 320 × 320 píxeles por defecto, sin ampliar imágenes pequeñas. `Settings.width` y `Settings.height` aceptan enteros entre 64 y 4096. Se admiten fotogramas BGR `uint8` de tres canales y tiempos no negativos, finitos y no decrecientes. Los límites de bytes e ítems del búfer deben ser enteros positivos. Estos límites acotan el preprocesado y el payload retenido; no limitan la memoria que use el decodificador al recibir el vídeo original.

La CLI incluye `visual_activity` en su JSON con intervalos, fracción máxima de cambio y motivo de cierre. Retiene los últimos 128 episodios como máximo, configurable con `--max-episodes` (1–4096), y cuenta cuántos metadatos ha descartado. No guarda imágenes en el informe. Ver [contrato temporal y limitaciones](docs/EPISODIOS.md) antes de usar estos intervalos en experimentos.

## Documentación
[Roadmap](docs/ROADMAP.md) · [TFG](docs/TFG.md) · [Experimento 001](docs/EXPERIMENTO_001.md) · [Evaluación](docs/EVALUACION.md) · [Historial](CHANGELOG.md) · [Seguridad](SECURITY.md).

## Privacidad y propiedad intelectual
No publicar grabaciones de personas, credenciales, datos privados o pesos no autorizados. No identificar personas ni construir historiales personales generalizados o puntuaciones individuales de peligrosidad. Las alertas futuras deben referirse a acontecimientos observables y requerir revisión humana. Licencia pendiente de acuerdo de socios; repositorio público no equivale a licencia de reutilización.
