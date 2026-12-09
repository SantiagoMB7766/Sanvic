# Conciliación de grupos e informes de objetos

Laboratorio offline de DEC-S-GROUP-EVAL (#51). Independiente del núcleo
matemático candidato #177: no cambia lectores, evaluador, runtime ni contratos.
La salida incluye GroupCounts por grupo y cuatro huellas SHA-256. Aún no
publica inferencia estadística. No requiere dependencias adicionales.

## Admisión

- Manifiesto de corpus completo y ordenado, incluyendo otras particiones.
- Referencias JSONL de exactamente una partición seleccionada; se exige
  cobertura completa de sus sesiones (índices 0 a frame_count-1).
  Un frame anotado vacío es negativo de objetos de la taxonomía, no un
  hueco. Una anotación ausente impide esta comparación.
- Dos informes SessionReportReader con idénticos parámetros, partición,
  sesiones y soporte por clase cotejado contra las referencias; se
  verifican los footers y huellas al final.
- Rechazo de grupos que cruzan particiones, hashes de medios repetidos,
  sesiones ajenas, anotaciones faltantes, informes truncados o sobrantes.
- Cobertura de predicciones por modelo se conserva incluso si difiere:
  no inferir que los frames alineados son los mismos a partir del conteo.

Los informes no contienen predicciones crudas: la conciliación no prueba
que las cajas, el matching o la huella declarada de predicciones sean
auténticos. Tampoco acredita independencia, derechos, representatividad,
verificación de bytes de vídeo ni ausencia de fuga semántica entre grupos.
Una futura comparación neuronal deberá verificar además las predicciones
y admisiones canónicas. No completa C03–C05, M01–M03 ni O02.

## Coste y referencia

Se recorren secuencialmente los cuatro flujos. El estado auxiliar conserva
identidades de grupos y hashes de sesiones (máximo 10.000 sesiones por
CorpusManifest), conteos por grupo, una fila de cada lector y el soporte
por clase de una sesión. No guarda fotogramas o cajas históricas ni
repite la inferencia. Complejidad lineal en filas y objetos leídos,
incluida la validación de los informes; sin benchmark todavía.

Referencia metodológica: scikit-learn, Cross-validation iterators for
grouped data, https://scikit-learn.org/stable/modules/cross_validation.html
y GroupKFold, https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.GroupKFold.html.
La separación declarada de grupos evita un cruce estructural pero no
demuestra independencia. No se incorpora código de terceros.

Pruebas: python -m pytest -q tests/test_group_reconciliation.py.
Siguiente: revisión independiente y conexión explícita con #177 una vez
integrados ambos módulos; no usar intervalos sobre datos sin reconciliar.
