# ADR 0021 — Filtrado por clase antes de IoU en NMS

Calcular intersección y unión solo para candidatas de la clase del primer elemento pendiente; otras clases nunca se suprimen. Si todas las candidatas comparten clase, usar el camino directo. Mantener el orden estable de candidatos ya puntuados y el umbral estricto existente. Así se conservan índices y boxes sin cambiar la interfaz usada por YOLOX-S y NanoDet. Ver [EXPERIMENTO_013](../EXPERIMENTO_013.md) para comparación y límites. No ajustar score ni umbral basándose en dibujos.
