# ADR 0001 — Emparejamiento de eventos

Estado: propuesto en PR de issue #6.

Usar cardinalidad máxima en vez de asignación voraz por IoU para obtener conteos correctos bajo el criterio elegido. Implementación iterativa sin dependencias nuevas. El objetivo es contar pares elegibles; no optimizar la calidad del emparejamiento en IoU ni la latencia. Mantener el contrato de evaluate_events. Validar con contraejemplos, oráculo exhaustivo y camino largo. No cambiar umbrales de alertas ni afirmar mejoras de un modelo de detección.
