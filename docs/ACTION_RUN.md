# Acciones observables · empezar y retomar (#280)

## Ruta desde main

El recorrido de consola #285, productor y API, replay y evaluación offline
ya tienen código integrado. Usa un único checkout actualizado de main;
no prepares tres worktrees para el uso ordinario. La composición #320 y los
laboratorios #321–322 están integrados, pero no convierten los experimentos
generados en una demostración neuronal validada sobre vídeo real.

- [Consola y revisión de acciones](ACTION_DEMO.md): fixture sintético y replay
  generado exacto de #288, con persistencia y recuperación local.
- [Studio y trabajos generados](STUDIO_JOBS.md): laboratorio opt-in, con sus
  requisitos específicos de entorno, pesos y manifiesto. No habilita por sí
  solo cámaras ni medios externos. No confundir con la candidatura #328.
- [Demo de webcam](WEBCAM_DEMO.md): herramienta de detección de objetos, no
  la consola de acciones ni un clasificador validado de incidentes.

## Preparación única

En un checkout limpio de Sanvic, sin descartar cambios locales, comprueba
`git status --short`, sitúate en main y actualiza con
`git pull --ff-only origin main`. No dupliques el entorno si ya corresponde
al lock actual. Para prepararlo en macOS/Linux con Python 3.12:

```bash
umask 077
python3.12 -m venv .venv
.venv/bin/python -m pip install --require-hashes --only-binary=:all: -r requirements-dev.lock
.venv/bin/python -m pip install --no-build-isolation --no-deps -e '.[test,quality,backend]'
.venv/bin/python -m pip check
.venv/bin/python -m sanvic.cli --seconds 12
```

Detente al primer fallo. Usa Node según `frontend/.nvmrc` (26.14.0).
Para Windows, consulta la guía de webcam y las limitaciones de cada
lanzador: la consola `tools.action_demo` usa comprobaciones POSIX del
directorio privado; no se acredita su ejecución nativa en Aorus.

## Hoy · consola

Desde la raíz, si aún no tienes el frontend compilado para este checkout:

```bash
node -v
npm --prefix frontend ci --no-fund --no-audit
npm --prefix frontend run build
.venv/bin/python -m tools.action_demo
```

En siguientes arranques basta repetir el último comando con la misma
carpeta de estado. Sigue [acceso y revisión de #285](ACTION_DEMO.md).
Las credenciales locales cambian al reiniciar; no repetir una decisión sin
consultar primero la revisión conservada. Inicio, confirmación y borde
exclusivo son instantes distintos. Corte sin cierre respaldado o EOF no
producen alta.

Para replay, `--generated "$OUT"` admite solo el export generado exacto
documentado en ACTION_DEMO; no acepta un V4 privado arbitrario ni requiere
volver a entrenar. Conserva el sello externo, no sustituyas su huella.

## Al recibir originales autorizados · laboratorio

Y16 y el cierre DEV están en pausa; TEST permanece cerrado. No ejecutar
una nueva campaña, importar originales o abrir referencias/predicciones
por esta guía. Con autorización específica futura, reutilizar la carpeta,
el lote, el export y los recibos ya existentes, conservando originales,
identidad, PTS nativos, cobertura, permisos y sellos. Los protocolos
[de anotación](ACTION_ANNOTATION.md),
[del laboratorio DINO histórico](ACTION_DINO.md) y
[de sesiones largas](ACTION_LONG_SESSIONS.md) describen procedimientos
concretos, no autorización de ejecución. No repetir extracción o ajuste
si existe el export íntegro y compatible; verificar primero el artefacto
y el entorno correspondiente. La cabeza no lineal V4 no equivale al
replay lineal de #288.

## Santiago · entrega de prueba entre checkouts

La [receta histórica fijada](https://github.com/SantiagoMB7766/Sanvic/blob/e3e79fc32b0e6a1edaa20603c5b25e8626b1ae67/docs/ACTION_RUN.md)
conserva íntegramente los tres SHA, el árbol de composición, los comandos
de recuperación del anotador y la comprobación generada #288/#289 (sello
y vector esperado `2 2 20`). Usarla solo para reproducir ese ensayo
histórico en su entorno exacto, no como procedimiento de instalación
ordinario. Las herramientas de evaluación están disponibles desde main;
no crear copias de medios o modelos para repetir un transporte ya
acreditado. Un resultado sobre símbolos generados no mide eficacia real.
