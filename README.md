# Sanvic — Alpha 0.1

Proyecto experimental de inteligencia visual contextual para seguridad, con procesamiento local, supervisión humana y optimización de recursos. También sirve de base de investigación para el TFG de Matemáticas e Ingeniería de Software.

## Estado actual
Motor de vídeo sintético, webcam y archivos locales; detección de cambios visuales, muestreo adaptativo, búfer acotado y evaluación matemática de intervalos con emparejamiento de cardinalidad máxima. No hay todavía un modelo neuronal ni detección semántica de incidentes. No utilizar en vigilancia operativa.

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
Antes de programar, leer [AGENTS.md](AGENTS.md), consultar main y las issues, crear una rama y abrir PR. Cada PR debe documentar cambios, pruebas ejecutadas, limitaciones y mediciones. No modificar main directamente. Actualizar README si cambia el estado, CHANGELOG para cambios y docs para experimentos. Ningún agente debe asumir que otra IA conoce conversaciones privadas.

## Arquitectura
- sanvic/sources.py: fuentes y liberación de captura.
- sanvic/engine.py: análisis básico y muestreo adaptativo.
- sanvic/buffer.py: búfer por edad, bytes e ítems.
- sanvic/evaluation.py: métricas temporales por evento, sin perder aciertos por una asignación voraz.
- tests/: pruebas automatizadas.
- docs/: investigación, experimentos y roadmap.

La detección básica inspecciona todos los fotogramas. El búfer guarda JPEG reducidos en RAM, no el vídeo original. Los resultados de payload no representan RSS ni energía. Las métricas temporales no validan todavía precisión semántica.

## Documentación
[Roadmap](docs/ROADMAP.md) · [TFG](docs/TFG.md) · [Experimento 001](docs/EXPERIMENTO_001.md) · [Evaluación](docs/EVALUACION.md) · [Historial](CHANGELOG.md) · [Seguridad](SECURITY.md).

## Privacidad y propiedad intelectual
No publicar grabaciones de personas, credenciales, datos privados o pesos no autorizados. No identificar personas ni construir historiales personales generalizados o puntuaciones individuales de peligrosidad. Las alertas futuras deben referirse a acontecimientos observables y requerir revisión humana. Licencia pendiente de acuerdo de socios; repositorio público no equivale a licencia de reutilización.
