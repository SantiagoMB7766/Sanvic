# Estabilidad local sintética: 3.600 segundos (#94)

8 de diciembre de 2026, Apple M3 macOS ARM64, código `9ffbcc7`, perfil constante con cuatro trabajadores y presupuesto de estado de 24 MiB. Python 3.12.15, SQLite 3.53.1, FastAPI 0.165.2, Uvicorn 0.56.0, Node 26.14.0 y Vite 8.4.1.

| Medición | Resultado |
|---|---|
| Duración y cobertura | 3.600,04 s; 121 muestras; cero ticks omitidos. |
| Lecturas | 14.040 HTTP 200; p50/p95/p99 16/26/32 ms. |
| Escrituras | 360 HTTP 201; p50/p95/p99 12/21/26 ms. |
| Errores y reinicios | Cero errores HTTP o de transporte, cero reinicios, ambos servicios sanos en las 121 muestras. |
| Backend | RSS inicial/mínimo/pico/final 53.392/32.864/54.656/47.696 KiB. CPU acumulada final 70,92 s. |
| Frontend | RSS 123.536/72.064/123.536/80.256 KiB. CPU acumulada final 23,89 s. |
| Gestión | CPU acumulada supervisor 7,79 s y guardianes 2,03/2,04 s. |
| Almacenamiento | SQLite 32 → 192 KiB; archivos medidos del estado 34.263 → 198.103 bytes; 360 eventos; integridad y FK correctas. |
| Parada | Puertos liberados y cero procesos sospechosos del ensayo. |

Percentiles en intervalos de 1 ms redondeados hacia arriba. RSS viene de `ps`; CPU acumulada no mide energía. El host compartió demos anteriores, pruebas Python/ONNX, navegador, compilaciones, preparación de wheels y auditorías; con prioridad reducida cuando fue viable. Descendió el espacio libre del volumen mientras el estado de la prueba creció 163.840 bytes: la variación del volumen no es consumo de SQLite del ensayo. No comparar como referencia aislada ni inferir capacidad del piloto, deriva de largo plazo o semántica. No se ejecutaron ensayos de 8 ni 24 horas.

El [resultado publicado en #94](https://github.com/SantiagoMB7766/Sanvic/issues/94#issuecomment-7515110539) conserva el SHA-256 del JSON completo de `reports/soak-miguel-3600s-2026-12-08.json`.
