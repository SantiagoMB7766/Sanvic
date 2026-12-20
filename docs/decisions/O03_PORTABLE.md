# DEC-M-O03-PORTABLE r1 · archivo local CPU

Miguel, DEC-M-UNICA20 r1. [Reserva y alcance](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7896416938),
[protocolo previo](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7896497310),
[SHA de archivo](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7896535318) y
[extensión previa de duración a Windows](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7896556646).

## Qué debe demostrar O03

El [registro original](https://github.com/SantiagoMB7766/Sanvic/blob/be39c0e/docs/SANTIAGO_PROGRESS.json)
exige estabilidad prolongada y portabilidad del motor IA, y señala Windows/equipo de
Santiago y los destinos acordados. Se conservan el [retest físico de Windows](../WEBCAM_DEMO.md#retest-físico-windows--10-de-diciembre-de-2026-evidencia-parcial-o03)
y las [campañas Aorus](../DETECTOR_SOAK.md) con sus límites. El
[destino del primer MVP](https://github.com/SantiagoMB7766/Sanvic/issues/280#issuecomment-7894102223)
es el Mac M3, archivo local. La referencia ejecutable es el custodio de
[entrega visual](VISUAL_DELIVERY.md), no la vista previa interactiva.
Los controles nativos adicionales son Windows y Linux x64 en runners estándar
virtualizados. No implican ejecución de esta ruta en el Aorus, validación de
webcam/WSL, piloto ni una tercera máquina física identificada.

| Pregunta | Criterio y alcance |
|---|---|
| Reproducibilidad local | Mismas filas y cierres canónicos al repetir un archivo en el mismo proceso. Intentos, dominios y tiempos son nuevos. |
| Identidad binaria | Mismos bytes de modelo, medios y píxeles. Conservar FP32 y scores originales. No hay requisito documentado de igualdad binaria de salidas entre arquitecturas. |
| Equivalencia numérica | Guardas adicionales entre destinos, antes de inferir los MOV: Δscore ≤0,0001 (0,01 punto porcentual), Δcoordenada ≤0,01 px, IoU ≥0,999, Δproyección ≤0,01 mm. Son centésimas de las unidades de trabajo y como máximo una milésima de área no coincidente. No son tolerancias de calibración ni de eficacia. |
| Equivalencia semántica | Sin cambios de admisión, detecciones, clase, orden, segmentos, pérdida, confirmación ni dictamen. Ningún margen compensa un cambio discreto. Igualdad en estos controles no demuestra corrección física. |
| Equivalencia funcional y portabilidad | Abrir y verificar el archivo, decodificar, cargar el export, inferir, seguir, verificar, publicar una vez, releer SQLite, verificar testigos y cadena, retirar y drenar. `local_delivery` es el punto observable. Un hash de adaptador no acredita esta ruta. |
| Estabilidad temporal | Proceso persistente, sin reinicios ni pausas de cadencia, lectores nuevos, primera ronda completa con ≥1800 s dentro de la ruta. Cero errores y omisiones, comprobar coste y deriva. No exigir los mismos FPS. |

## Reutilización y límites

Motor de `802ff035`, idéntico al de [#454](https://github.com/SantiagoMB7766/Sanvic/pull/454).
Se reutilizan los 1888,425 s en M3 de [#455](https://github.com/SantiagoMB7766/Sanvic/pull/455),
con archivos DEV autorizados y límites originales, y el ensayo de retirada y
sustitución de [#452](https://github.com/SantiagoMB7766/Sanvic/pull/452).
El candidato de procesamiento es YOLOX-S. NanoDet FP32 es un relevo bajo
concesión, no una alternativa de igual cobertura.

La comparación común usa solo dibujos y archivos neutrales, sin transportar
medios originales. Una ronda común en M3, campaña sostenida en cada x64.
No se comparan tiempos como si los MOV generados fueran los DEV. Los tres
dibujos del [diagnóstico](../O03.md) no son entradas de confirmación.
El umbral de 1 Hz amortizado en x64 es un presupuesto de laboratorio offline;
no modifica la puerta M3 de 0,40 s/cuadro +3 s por archivo. Un cambio de
motor, modelo, ruta, contrato o destino obliga a comprobar la equivalencia
del alcance afectado antes de reutilizar evidencia.
