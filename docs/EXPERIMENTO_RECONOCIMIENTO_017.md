# Fases 15–17: transferencia YOLOX y siguiente contraste visual

12/12/2026 · #51 · Relevo documental de Miguel. Fuente: informes agregados
publicados por el agente que ejecutó los laboratorios locales. No se han
recuperado desde esta sesión los pesos, imágenes, referencias ni scripts
privados, ni se ha repetido inferencia. [Fase 14](EXPERIMENTO_RECONOCIMIENTO_014.md)
sigue siendo la descripción detallada integrada del último lote anterior.

## Resultados y límites

- [Y15](https://github.com/SantiagoMB7766/Sanvic/issues/51#issuecomment-7650572775):
  diez entrenamientos de transferencia, cabeza completa, neck y backbone
  parcial, diez ONNX y una combinación. Negativos sintéticos, imágenes
  reales parcialmente anotadas con celdas no adjudicadas excluidas de la
  pérdida de fondo. E localiza 572/1003 frente a COCO 526/1003 a top3
  e IoU >= 0,50 (81 ganancias y 35 pérdidas). E produce 58 frente a 9
  propuestas en 48 fondos generados a corte numérico 0,25; no se acredita
  igualdad de calibración ni FP reales. H obtiene 52/106 Bottle y 50 frente
  a 45 reconocimientos correctos aceptados en 192 consultas combinadas.
- [Y16](https://github.com/SantiagoMB7766/Sanvic/issues/51#issuecomment-7650961679):
  piloto CPU 8 pasos y dos continuaciones 32 pasos, lote 2, RSS pico
  <=986 MiB, sin nuevos swapouts. E4 557→556, E5 556→555/1003;
  sin ganancia semántica. Los cortes de Y15 fueron por swapouts globales,
  sin atribución causal individual. 78 imágenes adquiridas, controles
  negativos fotográficos provisionales. Dos ONNX privados.
- [Y17](https://github.com/SantiagoMB7766/Sanvic/issues/51#issuecomment-7652413532):
  5173 originales semánticos, 5068 grupos declarados, 64 clases.
  La regla mixta usa el lineal de 5142 originales y el clasificador previo;
  no confundir el tamaño del inventario con el soporte exacto del candidato.
  DINOv2 congelado. En el lote minoritario de desarrollo de 42 consultas,
  3→17 aceptaciones correctas; en el desarrollo general, 237 correctas,
  13 confusiones y 50/593 falsas aceptaciones, con 8/293 en calibración.
  No es un contraste ciego ni una garantía de riesgo fuera de calibración.
  Pool espacial 3236 fotos / 7326 cajas parciales. 4058 pasos en 14 perfiles;
  154/154 coincidencias de ranking/clase de exportación en sondas.
  Dos semillas de siluetas E5: 570 y 571/1003 frente a 556/1003 del
  padre E5, Bottle 39→48/106, pequeños 49→47/141. E histórico conserva
  572/1003 sin corte adicional. Con nueve propuestas sobre 48 fondos
  generados igualadas en calibración, E5 repetición localiza 564 y E 508;
  no se ha acreditado la tasa de FP en fotografías reales.
  Combinado 246 frente a COCO 230; en 127 cajas nuevas 60 frente a 65
  y en montaje de 37 referencias 16 frente a 18. No combinar estos
  denominadores ni extrapolar a cámara. Dos paradas por presión y
  reanudaciones sin aumento observado de swapouts. QA comunicado por
  OpenCode: 3372 pass, 7 skip, CLI, Ruff, pip check y auditoría estricta
  sobre base 450c1d7. No es QA ejecutado por esta sesión.
- No se dispone de AP/mAP, precisión espacial global, eficacia física,
  continuidad ni validación independiente de estos candidatos. Los 224
  trabajos de revisión siguen pendientes. Y17 conserva una primera
  selección de 40 y otras 24 separadas; no afirmar que son nuevos
  independientes, ni sumar al inventario sin comprobar identificadores.

## Siguiente entrega concreta: revisión y contraste, no más barridos

1. Recuperar localmente la selección priorizada Y17 y el inventario ciego
   de Y16 (80 + 144 tareas); verificar identidad y no duplicar tareas.
   Mantener sellados todos los tests y reservas. No mostrar predicciones,
   scores, modelo de procedencia ni resultados al anotador. Si la selección
   fue dirigida por discrepancias, documentarla como tal: no representa
   una muestra aleatoria del comercio.
2. Revisar primero las 40 tareas priorizadas: fondos reales, pequeños,
   desacuerdos E5/COCO y minorías. Marcar cada objeto objetivo, caja,
   clase o desconocido, incertidumbre y regiones ignoradas. Declarar
   exhaustividad solo respecto a un ámbito explícito de clases/objetos
   realmente inspeccionado. Un fondo vacío exige comprobación exhaustiva
   de ese ámbito. Si hay duda, marcar parcial/provisional; no imputar
   ausencia. Guardar y exportar localmente; comprobar progreso y versión.
3. Congelar el conjunto revisado antes de contrastar predicciones;
   preservar revisiones y procedencia por grupo. No reciclar las mismas
   referencias para ajustar umbrales y declarar evaluación independiente.
   Separar el lote dirigido de cualquier muestra nueva predeclarada por
   grupo/fuente. Si se usa para seleccionar, sigue siendo desarrollo.
4. Para contraste espacial, reutilizar la implementación de Santiago
   [#269](OFFLINE_SPATIAL_CONTRAST.md) y [#264](OFFLINE_SPATIAL_BUDGET.md).
   Confirmar orden de perfiles, coordenadas y correspondencia por imagen
   antes de convertir. COCO, E5 padre, las dos semillas Y17 y H como
   perfiles iniciales, E/E4 como diagnóstico si están disponibles y
   congelados. Comparar top3 IoU 0,50, con diagnóstico IoU 0,75 y top1,
   sin usar referencias para generar propuestas. Conservar emparejamiento
   uno a uno, faltantes, propuestas efectivas, ganancias/pérdidas y
   sensibilidad por grupo. FP solo en imágenes exhaustivas con predicción
   de ambos perfiles y ámbito compatible. Si no existen, declarar no
   estimable. No prometer igualdad de riesgo real con calibración sintética.
5. Para semántica, congelar el clasificador y rechazo antes de evaluar;
   comparar regla mixta Y17 con Y14 sobre las mismas cajas. Reportar
   aciertos aceptados, errores de clase, desconocidos aceptados,
   abstenciones, cobertura, denominadores por grupo y minorías. Separar
   cajas de referencia de cajas detectadas. Usar [#273](OFFLINE_REVIEW_BOUNDS.md)
   para límites de población finita parcialmente revisada solo cuando se
   conozcan los conteos de revisados/pendientes del atributo; las cotas
   no son intervalos de confianza ni estimaciones poblacionales futuras.
6. Antes de compartir datos, acordar canal privado autorizado, alcance,
   licencia y revisión independiente con Santiago; no publicar medios,
   pesos, rutas privadas ni expedientes en GitHub. El contraste de
   Santiago sigue siendo de su responsabilidad. No modificar contratos.
7. Decidir nuevo entrenamiento solo tras localizar el error dominante:
   fondo real, omisión pequeña, caja, semántica o rechazo. Mantener COCO
   operativo y preservar E5/E/H y las versiones anteriores. No promover
   automáticamente el perfil de mayor cobertura. Un avance en desarrollo
   no acredita detección de incidentes ni cambios de criterios.

## Decisión de continuidad

El candidato E5 Y17 es una prioridad de contraste, no un sustituto aprobado.
La regla mixta semántica merece contraste por minorías y desconocidos,
pero no demuestra mejora uniforme. Las regresiones de 60/127 frente a
65/127 y 16/37 frente a 18/37 impiden seleccionar por el agregado histórico.
No lanzar otra campaña de ajuste repetitivo sin nuevas referencias útiles.
Puede avanzarse de forma independiente en herramientas offline compatibles,
sin cámara, sin integración operativa y sin invadir acciones temporales
#276/#277. Mantener T01 y los criterios oficiales sin cambios.

Este relevo no incorpora código ni resultados nuevos. Se ha cotejado
contra los tres comentarios de origen y las guías integradas. No se han
ejecutado suite local, CLI, Ruff ni auditoría en esta sesión; CI exigida.
