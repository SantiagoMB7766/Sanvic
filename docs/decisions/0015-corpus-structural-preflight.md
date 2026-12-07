# 0015 - Comprobación estructural separada de la auditoría de corpus

Fecha: 2026-12-07. Estado: propuesta implementada en la rama de #50, pendiente de revisión/integración.

`audit_corpus()` devuelve correctamente informes de corpus parciales y particiones vacías. Ese éxito de validación no expresa si el inventario reúne los mínimos predeclarados para un estudio. Cambiar su semántica rompería el flujo de preparación de datos y podría solapar contratos compartidos.

Se añade `corpus_preflight.py`, que llama al auditor completo sin modificar formatos/API. Recibe clases objetivo, particiones y mínimos explícitos; exige anotaciones completas en las particiones requeridas y comunica fallos de soporte sin ocultarlos. La CLI devuelve 2 con diagnóstico completo si el corpus válido es insuficiente, 1 si no puede validarse y 0 únicamente si cumple los mínimos estructurales. Reutiliza el parser y el escritor de publicación exclusiva; no incorpora dependencias ni procesa imágenes.

No se automatizan consentimiento, independencia, alineación con bytes reales, calidad de anotación ni potencia estadística. Los mínimos de sesiones por clase no equivalen a mínimos de grupos independientes por clase. Los negativos del auditor son sesiones sin ninguna clase, una condición más restrictiva que ausencia de la clase objetivo. Se mantiene una lista de revisión manual, incluso cuando pasan los controles.

La ausencia de un corpus autorizado sigue bloqueando el cierre de #50. No se modifican detectores, umbrales, captura ni contrato v1. Las pruebas incluyen datos parciales, clase ausente, grupos insuficientes, partición vacía, footer inválido y publicación/errores por CLI.
