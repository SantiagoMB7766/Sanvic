# Hipótesis locales del borde de la base

R2 offline, 17/12/2026. `offline_base_rim` separa la localización de un
borde basal de la etiqueta elevada del tracker. No acredita apoyo,
huella, identidad, calibración ni continuidad; T02 sigue pendiente.

`locate_base_rim` recibe un gris y una ROI explícita de hasta 256×256.
Extrae Canny sin morfología ni relleno de huecos y agrupa píxeles de cada
banda conectada. La doble interfaz de una misma banda no se cuenta como
dos bordes; los anillos separados siguen siendo candidatos distintos.
No se elige automáticamente el más grande. Se ignoran fragmentos de menos
de 20 píxeles, sin afirmar ausencia de otros bordes.

Cada ajuste usa hasta 512 puntos observados. Centra sus coordenadas en
float64 antes de la conversión a float32 de OpenCV. Hasta tres ajustes
recortan como máximo un cuarto de los puntos; si el conjunto de soporte no
converge, se abstiene. Exige 12 de 16 sectores angulares, semiejes dentro
del perfil, razón de ejes ≤5 y desplazamiento radial limitado. Un arco
incompleto puede tener un ajuste numérico excelente y seguir siendo inadmisible.
Estos controles no prueban que el borde pertenezca a la base real.

Perfil experimental: Canny 60/120, semiejes 6..128 px, residuo radial máximo
1,5 px. El residuo no es distancia ortogonal ni cota del error físico.
`image_envelope` calcula los extremos del modelo elíptico y permite padding
externo explícito; ese padding no se deduce automáticamente del residuo.
El redondeo numérico no certifica localización ni distorsión.

Hay un máximo de 128 componentes elegibles y ocho candidatos. El exceso
lleva a abstención, sin seleccionar solo los primeros. La memoria de imagen
depende de la ROI, no de la duración ni del tamaño de la imagen completa;
no se conservan cuadros. El etiquetado cuesta O(A), cada componente usa su
rectángulo y hasta tres ajustes acotados, con A≤65536 y P≤512. Los rectángulos
pueden solaparse; no afirmar que todo el trabajo es lineal en A. El peor caso
de sus barridos está acotado por 128A, además del coste nativo de ajuste.

## Diagnóstico físico de desarrollo

Dos imágenes iniciales expuestas: primer cuadro de A y fotografía existente
de la base con regla, tratadas por separado. Se comprobaron los bytes de
ambos originales contra la recepción. No se repitió el seguimiento de 614
cuadros ni una campaña temporal; la lectura de un cuadro no acredita EOF.
El vídeo usa su orientación y reducción existente a ancho 1200. La foto
se reduce en memoria a 1000 y después a 600. Sin JPEG intermedio ni
transferencia de homografía entre fuentes.

El perfil no recupera un borde completo admisible en ninguna de las dos
ROI: ambas devuelven `insufficient_rim`. No se fuerza una elipse ni se
establecen indicadores físicos verdaderos. La regla, los anillos del vidrio,
los bordes fragmentados y el arco basal parcialmente visible requieren un
tratamiento posterior; este resultado no demuestra que la información física
sea irrecuperable. Las medidas nominales existentes, incluido diámetro 80 mm,
siguen sin tolerancias cuantificadas y no se usan como cota certificada.

Se corrige durante desarrollo el presupuesto de trabajo: contaba también
fragmentos que nunca eran elegibles para ajuste. Ahora cuenta componentes
de al menos 20 puntos; conserva el límite de ajustes y la abstención por
exceso. También se corrigió el recorte de la foto mediante reducción previa
para contener la región completa dentro del presupuesto.

La receta y los resultados exactos permanecen en la carpeta física privada
y el índice único. Las repeticiones de coste sobre la misma imagen son
diagnóstico local, no observaciones independientes ni rendimiento Aorus.

## Verificación y continuidad

```bash
python -m pytest -q tests/test_offline_base_rim.py
```

27 casos: elipses de solución conocida, giros, extremos contrastados con
muestreo paramétrico independiente, arcos cortos, líneas, oclusión, anillos
concéntricos, borde/recorte, cambio de origen, fragmentación y datos inválidos.
En el vector generado con desplazamiento de 700000 px, el error máximo de
semieje de la conversión float32 sin centrar es 0,001373291 px; centrar antes
da 0 en los semiejes devueltos en ese vector. No es una garantía de error cero
general ni una medida de precisión sobre vídeo real.

Próximo paso: contrastar una agrupación acotada de arcos fragmentados con
restricciones nominales del plano y del diámetro, conservando las soluciones
múltiples y la incertidumbre externa. Reutilizar `PlaneProjection` y
`PhysicalObservation` cuando exista una huella admisible; una elipse de
imagen o la etiqueta nunca activan por sí solas la evidencia física.
