# MVP16 · ensayos locales, sin activación

Propuesta EOF r1 de Santiago para el defecto de #317: el acuse del hijo tras
agotar el decodificador debe validarse antes de confirmar cada segmento;
el último exige también terminación correcta y cero bytes extra. La lectura
rechaza partes antiguas sin acuse. No hay migración ni activación: falta cotejo
independiente de Miguel. Ver [detalle del diseño](decisions/MVP16.md).

Regresiones sin pesos: `python -m pytest -q tests/test_mvp16.py tests/test_mvp16_eof.py`.
Comprueban error del hijo, trailer, fallo de decode tras el último cuadro,
bytes antes del acuse, mapa/cantidad/digest alterados, pausa final, prefijo/retry,
skip, consumo parcial, diarios antiguos y lecturas cortas. Los tests del
transporte original conservan paridad BGR/PTS para 600 y 1500 generados.

Punto de partida #316 `7e0485b3`, sobre #315 `296876b1`, #314 `8dc5a690` y main
`99c3ae23`. [Cotejo por pares](https://github.com/SantiagoMB7766/Sanvic/pull/316#issuecomment-7716621204).
El primer verify de #316 consumió 550 s instalando Chromium/deps y agotó
los 10 min en e2e; intento 2 verde sin cambio de código. [Diseño R3](decisions/MVP16.md).
La base de la PR incorpora después `cd1f34b` (espaciado entre capturas,
sin cambios en el dibujo de este experimento).

## Reproducir

En un worktree limpio con el entorno de SECURITY.md, backend y PyAV 19.1.0
instalado en ese intérprete (los hijos históricos no heredan siempre
PYTHONPATH), `python -m pytest -q tests/test_mvp16.py tests/test_studio*.py`.
Sin PyAV se omiten casos multimedia. En frontend seguir el workflow vigente;
`SANVIC_IMPORT_REHEARSAL=1 npm run test:e2e -- studio.spec.ts` habilita el
caso de preparación local. El laboratorio nuevo no está montado en Studio.

En proceso neuronal limpio **sin importar av**, offline, con DINOv2-S
verificado y paquete privado V4 ya cotejado por el custodio (incluidos
adaptador, motion y cabeza), rutas `Path` e identidad esperada independiente:

```python
from tools.mvp16_worker import Worker
from tools.mvp16_bench import continuity, occlusions

worker = Worker(weights, adapter, expected)
for n in (600, 1500):
    print(continuity(worker, n))  # dos concesiones experimentales separadas
print(list(occlusions(worker)))
```

`continuity` abre un diario temporal por ensayo, pausa tras el primer EOF,
reabre SQLite y exige igualdad completa con la ejecución continua, incluidas
huellas de filas, relojes y evidencia. El extractor en memoria se reutiliza
en serie. `test_crash_replay_and_withdrawal` mata con `os._exit` un doble
después de confirmar el primer segmento y recupera en otro proceso. No
confundir esas dos pruebas. `history` devuelve segmentos y revisiones;
`snapshot(..., play=i)` regenera bajo permiso una ventana del acontecimiento
y coteja su JPEG. Último de 23: 44 cuadros recuperados en el ensayo 600.
`frontend/src/Mvp16.tsx` consume vistas del host y reutiliza Player; requiere
un host futuro que publique progreso, sustituya vistas al cambiar permiso y
atienda reproducción. No acepta material real.

## Medición exploratoria M3

Primer prototipo `8f10808`: un par por longitud, CPU un hilo, PyAV 19.1.0, extractor ya cargado, sin
HTTP ni dibujo de progreso; tiempos incluyen generación y diario. Parte de
la sesión coincidió con otros ensayos. No estimar aceleración frente a ASGI.

|cuadros|modo|s|FPS|DINO s|puntuados|cierres|
|---:|---|---:|---:|---:|---:|---:|
|600|continuo|18,65|32,17|16,91|588|23|
|600|pausa|18,63|32,21|16,60|588|23|
|1500|continuo|45,41|33,03|41,37|1476|57|
|1500|pausa|64,81|23,14|59,09|1476|57|

Segundo prototipo con UUID, revisión y geometría (otra pareja bajo carga,
sin aislar otros procesos): 600 continuo/pausa 19,43/22,36 s, 30,89/26,84
FPS; 1500 continuo/pausa 63,17/59,22 s, 23,75/25,33 FPS. DINO sumó
17,50/19,86 y 56,91/52,41 s. Igualdad exacta de partes dentro de cada
pareja, mismos totales puntuados y cierres. No se garantiza tiempo real.

Pico RSS padre 570 MB decimales. MVP15 ASGI 1500: 53,32 s, 57 cierres;
misma cuenta, no prueba de igualdad completa entre versiones. La nueva
ruta codifica JPEG solo para confirmaciones y no vuelve a copiar BGR
contiguo para inferir. Prueba separada 600, una pareja, caché FIFO 64 por
SHA de BGR exacto (`ExactCache`) frente a CPU: 20,40 vs 19,89 s, salida
idéntica; no adoptar. No compartir caché entre concesiones.

`compare` sobre extractor desechable, CPU y después MPS explícito, Torch
2.15.0, tres pasadas de 96 cuadros `speed`, misma preparación, retorno a CPU
incluido. CPU 32,34–35,52 FPS, p50 27,86–27,92 ms, p95 29,05–40,68;
MPS 40,01–53,50 FPS, p50 16,79–20,60, p95 24,33–26,29 ms. Diferencia
absoluta máxima de vectores 1,07e-6. RSS proceso 536 MB, no memoria GPU.
No se ejecutó la cabeza en MPS ni se adopta esa variante.

PyAV en hijo sin OpenCV y OpenCV en padre sin PyAV, dibujo sin rotación.
Por cuadro: ticks y base racional, SHA y BGR por tubería síncrona. Tres
pasadas sin inferencia: 600, 103,68 MB, decodificación+transporte+verificación
89–113 ms (total 457–496 ms); 1500, 259,2 MB, 237–298 ms (total 1,04–1,17 s).
RSS máximos padre/hijo 33/63 MB; no sumar como pico simultáneo. Mapas,
ticks y SHA BGR por posición idénticos al lector histórico, sin pérdidas ni
duplicados. Cancelación al primer cuadro con cierre del proceso. La ruta
histórica y los giros que invocan OpenCV siguen fuera de esta solución.

## Oclusiones y revisión

`occlusions` devuelve tipo, duración, cuadros perdidos, demora tras reaparecer
o None, asociaciones fuera de banda, puntuados y cierres falsos. Semilla 42,
96 cuadros a 25 Hz, movimiento horizontal sin acción vertical. Control y
parciales 8/35: 0 pérdidas, 92 puntuados cada uno. Completas 1/8/35,
distractor idéntico, iluminación, velocidad y retirada: 64 pérdidas desde
índice 32, 28 puntuados por caso. Sin readquisición en seis reapariciones;
0 cierres y 0 asociaciones fuera de la banda horizontal según centro.
No acredita identidad ni eficacia. La mesa comprimida MVP15 perdió 76 cuadros
con otra geometría y otra longitud restante. [Relevo](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7716728534).

Seguimiento solicitado por Santiago: `reacquisition(worker, kind, duration,
seam=96)` compara con un diagnóstico de nueva adquisición **descartado**.
Busca la textura inicial exacta 40×40 en el carril del dibujo; si es única,
inicia bloque V4 nuevo sin unir episodios. Referencia para IoU: región inicial
24×24 trasladada por el generador; medir IoU solo cuando hay caja y objetivo,
error si no intersectan, omisión si no hay caja. Visibilidad durante ocultación
0% o 50% parcial. En `full` 1/35, `speed` 8 y `full` 8 con costura 36,
reinicia al reaparecer, omite 1/35/8/8 en vez de 64 y puntúa 87/53/80/80
de 96. La base no tiene nuevo anclaje en la costura. `partial` 8 sigue con
92 puntuados; `light` 8 y `gone` 64 siguen con 64 omisiones. **`similar` 8:
64 cajas erróneas**, IoU media 1/3, 88 puntuados, 0 cierres falsos:
el distractor es la única copia visible mientras el original está oculto.
En `symmetric` 8, dos copias disjuntas en espejo al reaparecer impiden
reiniciar: 64 omisiones, 28 puntuados, 0 errores de asociación observados.
Unicidad de aspecto no demuestra asociación. No incorporar este atajo a V4.

Revisión ciega: custodio crea dos HTML con `tools.mvp16_blind.sheet` para
un ordinal, SHA de **copia JPEG autorizada y sin metadatos**, lista común de
14 clases, rol A o B y vencimiento Unix ≤1 h. Denegado por defecto; solo
tras comprobar derechos y alcance se indica `authorized=True`. Cada humano
en cuenta y carpeta separada, sin acceso a las exportaciones del otro.
Seleccionar la copia, arrastrar cajas, marcar dudas, decidir y exportar.
Sin almacenamiento compartido, carga de dictámenes ni predicciones.
`discrepancies` señala diferencias literales tras recibir ambas hojas;
no verifica autenticidad humana ni adjudica. El HTML offline no revoca copias
ya entregadas. Ninguna imagen Y16 habilitada. [Inventario agregado](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7716609509).
