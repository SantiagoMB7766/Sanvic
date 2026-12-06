# ADR 0005 — Datasets de objetos incrementales y cobertura explícita

Definir JSONL versionado, ordenado por sesión/frame y con manifiesto/footer. Leer con límite de bytes antes del parser, validar schema/duplicados/geometría y verificar cierre y contador. Un lector inválido no vuelve a un estado válido tras ignorar un error. Calcular hashes incrementalmente sin retener el corpus.

Alinear con un merge de flujos y memoria temporal de un frame por entrada. Anotaciones sin predicción aportan omisiones. Predicciones sin anotación son errores de cobertura, no fondo supuesto. Declarar el suelo de score aplicado al exportar y rechazar barridos por debajo de él.

Exportar directamente cada inferencia, incluida una lista vacía, independientemente de la cola de presentación. Publicar salidas completas en rutas nuevas con enlace duro exclusivo, sin sobrescribir datos ni hacer visible un export parcial ante errores manejados. Mantener el comportamiento previo de informe/CLI cuando no se pide exportación.

No tratar estas métricas por frame como métricas por acontecimiento. Quedan pendientes agregación estadística por sesión, comparación controlada de configuraciones y anotaciones representativas. No añadir intervalos de confianza que asuman independencia de frames correlacionados.
