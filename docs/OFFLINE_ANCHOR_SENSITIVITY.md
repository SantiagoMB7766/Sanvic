# Reproducción del diagnóstico de sensibilidad de anclas

RES-S-SENS-REPRO-20261210. Herramienta de laboratorio, no tracker operativo
ni lector de paquetes arbitrarios. Ejecutar únicamente con el ZIP privado
de recortes de confianza y el CSV humano original, fuera del repositorio:

    python -m tools.anchor_sensitivity <paquete.zip> <referencias.csv>

La salida JSON por stdout contiene agregados exclusivamente. No guarda
medios, coordenadas, rutas locales, hashes de datos privados ni predicciones
por fila. No requiere red. Conservar los originales en almacenamiento privado
y no borrarlos sin copia verificada. El código y los resultados agregados
no requieren duplicar el expediente ZIP en Drive. El repositorio público
no es un almacén de grabaciones ni de datos de validación privados.

## Alcance reproducible

Ocho ventanas W01–W08 del mismo grupo de desarrollo; 24 referencias
visibles puntuales. Frame 04 inicializa, 08 y 11 son objetivos, 00
no se lee. No equivale al protocolo de fotogramas consecutivos.
LK win21/nivel2/30/.01/minEig .0001; retorno <=1.5px, desplazamiento
<=32px, borde 11px; pérdida terminal para seguimiento secuencial.
Directo desde 04 es solo comparador de laboratorio. Nueve perturbaciones
de la semilla {-2,0,2}², incertidumbre hipotética ±0/1/2/4 por eje,
tolerancia 6px. No ajustar parámetros según estos resultados para después
presentar este grupo como test reservado.

## Resultados reproducidos

JSON completo idéntico al expediente privado anterior en el entorno
Python 3.13.5, NumPy 2.3.5, OpenCV 4.13.0, Linux x86_64, un hilo
OpenCV, OpenCL desactivado. 16 oportunidades por variante:

| Región | Dentro | Fuera | Indeterminado | Omitido | Media inferior/superior condicional (px) |
| --- | ---: | ---: | ---: | ---: | --- |
| 0 px | 14 | 0 | 0 | 2 | .68914/.68914 |
| ±1 px | 14 | 0 | 0 | 2 | .09526/2.06541 |
| ±2 px | 14 | 0 | 0 | 2 | .00473/3.47052 |
| ±4 px | 5 | 0 | 9 | 2 | 0/6.29235 |

Nueve perturbaciones: ocho 14 dentro/2 omitidas, una 13/3;
error medio condicional .68914–3.29143px. Comparador directo
13 dentro/3 omitidas, error medio condicional .69874px.
No son intervalos calibrados ni una validación independiente,
ni una comparación de las predicciones históricas de #218–#221.
T02–T04 permanecen pendientes. No prueba continuidad física.

## Memoria y controles

Carga una ventana de tres imágenes a la vez en vez de las 24.
Payload decodificado retenido: 733980→95550 bytes máximo (−87.0%);
no es RSS, memoria total, energía ni coste del tracker. Reutiliza
la variante de desplazamiento inicial cero; conserva orden de
agregación y todos los denominadores. Nueve ejecuciones alternas
de cada variante en los mismos datos, incluyendo decodificación:
mediana 43.033→45.314 ms. No se afirma aceleración.
Valida agenda, dimensiones declaradas y decodificadas, y ausencia
de entradas duplicadas para las imágenes requeridas. No es un
descompresor seguro para archivos no confiables.

Cinco pruebas sintéticas aprobadas y compileall correcto en entorno
local, sin checkout completo, lock, Ruff ni auditoría local; CI exigida.
No cambios de runtime, criterios, contratos, dependencias ni defaults.
