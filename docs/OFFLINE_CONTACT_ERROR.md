# Error independiente de máscaras de contacto

12/12/2026 · #52 · R2 · base ce3415c · RES-S-CONTACT-ERROR-20261212

## Qué mide y qué no

El [proveedor de contacto](OFFLINE_CONTACT_PROVIDER.md) requiere una cota
bidireccional externa de error de huella. Este evaluador offline calcula el
error observado de máscaras predichas congeladas respecto a referencias
independientes de centros de píxel. No genera máscaras ni las pasa al
productor. Una referencia debe representar contacto y no una silueta,
una caja, un negativo o un caso no adjudicado. Se presupone alineación
de imagen, procedencia, identidad del objeto de interés y referencia
revisada, sin inferirlas de dos matrices de igual forma.

`compare_contact_masks(reference, prediction)`: matrices uint8 2D
del mismo tamaño, con cada valor no nulo como centro de píxel. Límites
4096 por eje y 921600 píxeles. La referencia debe ser no vacía.
Predicción ausente (None) y vacía se contabilizan por separado y
devuelven distancia desconocida, nunca cero. Las máscaras no se
retienen ni modifican. Se admiten vistas no contiguas y de solo lectura.
`summarize_contact_errors` procesa resultados por grupo preasignado en
una pasada, conservando denominador, ausencias, vacíos, casos dentro y
fuera de un radio diagnóstico entre 0 y 32, y máximo observado entre
los casos comparados. El llamante debe garantizar exactamente un
resultado por oportunidad, alineación y separación de grupos; no
adjudica negativos ni certifica independencia por identificadores.

## Matemáticas

Para conjuntos finitos no vacíos P y R de centros, la distancia
dirigida h(P,R) es max sobre p en P del min sobre r en R de
max(|p_x-r_x|, |p_y-r_y|). Hausdorff H(P,R) es el máximo de h(P,R)
y h(R,P). La primera dirección mide exceso espacial y la segunda
falta espacial; ambas son necesarias. Usar DIST_C, máscara 3, sobre
la imagen con ceros en los centros del conjunto objetivo.
Moverse en ocho direcciones cuesta uno; se necesitan al menos
max(|dx|,|dy|) pasos y se alcanza con diagonales y rectas.
El máximo de las distancias en los centros del otro conjunto es
el valor dirigido exacto. Los valores 0..4095 son representables
exactamente en float32. El rectángulo de la unión contiene todos
los sitios y consultas; el recorte no altera ninguna distancia.

Si A es el área de imagen, B la del rectángulo unión, n y m los
tamaños de los conjuntos, la enumeración vectorizada usada de
oráculo cuesta O(n*m) en tiempo y espacio. El evaluador hace dos
barridos de soporte y dos transformadas, O(A+B) en tiempo,
O(B) en temporales para entradas contiguas, O(A) en el peor caso
de vistas que OpenCV deba copiar. Los mapas se usan de uno en
uno. Resumen de G grupos: O(N) tiempo, O(G) memoria, sin guardar
máscaras. No se estimó RSS, energía, memoria del productor ni FPS.

H(P,R) no es H(P,huella real). Si una cota externa independiente
certifica H(R,huella real) <= e en coordenadas coherentes, la
desigualdad triangular acota H(P,huella real) <= H(P,R)+e
para esa observación. No se certifica e ni se extrapola el máximo
muestral a otros frames. El radio del proveedor no cambia y no
se habilita ninguna escena o entrega de acontecimientos.

## Pruebas focales

Linux x86_64, Python 3.13.5, OpenCV 4.13.0 y NumPy 2.3.5,
pytest 9.0.2. 25/25 en 0,63 s y compileall aprobados. Se
enumeran 3969 pares no vacíos de la cuadrícula 2x3 y 300 pares
aleatorios de vistas no contiguas, con oráculo de pares explícitos
y ambas direcciones; además distancia 4095, máscaras de un
píxel, ausencia/vacío, tipos y límites y resumen por grupos.
La primera versión con cv2.compare escalar falló para 1x1;
la inversión binaria mediante NumPy elimina esa ambigüedad y
se repitieron todas las focales. Código y tests cotejados por
hash Git. Sin checkout global ni lock (DNS), suite integral,
CLI, Ruff y auditoría local pendientes de CI. No usar estos
resultados como evidencia de precisión real ni de un criterio nuevo.

## Comparación de coste aislado

Medianas CPU en microsegundos por pareja; un hilo OpenCV y
OpenCL desactivado; nueve bloques alternos, 20 llamadas por
bloque contra transformada completa, tres warmups por variante.
La base completa no incluye las comprobaciones de entrada,
por lo que no se le imputa ese coste adicional. Paridad de
ambas distancias. Canvas 720x720, rectángulos llenos de 255.

| Perfil | P->R / R->P px | Completa | Recorte | Reducción CPU |
|---|---:|---:|---:|---:|
| Compacto | 8 / 6 | 7732,366 | 185,501 | 97,60 % |
| Mediano | 20 / 30 | 7370,659 | 331,754 | 95,50 % |
| Separados | 685 / 685 | 7649,486 | 7520,912 | 1,68 % |
| Denso | 5 / 10 | 2225,076 | 1998,149 | 10,20 % |

En los perfiles separados y densos hay solapamiento de rangos de
bloque; no declarar un ahorro universal. Frente a enumeración
vectorizada, nueve bloques alternos de diez llamadas:

| Perfil | P->R / R->P px | Enumeración | Recorte | Reducción CPU |
|---|---:|---:|---:|---:|
| Mínimo 8x8 | 2 / 2 | 16,647 | 66,912 | -301,95 % |
| Pequeño 64x64 | 4 / 3 | 158,346 | 72,585 | 54,16 % |
| Moderado 128x128 | 5 / 5 | 2247,514 | 78,463 | 96,51 % |

El caso mínimo favorece la enumeración; no añadir una rama por
un microensayo. Los tiempos no son inferencia, latencia end-to-end
ni comparación de hardware. Reproducción:

```python
import cv2, numpy as np, time, statistics
from sanvic.offline_contact_error import compare_contact_masks, _directed

cv2.setNumThreads(1)
cv2.ocl.setUseOpenCL(False)

def masks(shape, ar, br):
    a, b = np.zeros(shape, np.uint8), np.zeros(shape, np.uint8)
    for out, (y, x, h, w) in [(a, ar), (b, br)]:
        out[y:y+h, x:x+w] = 255
    return a, b

def full(a, b):
    return _directed(b, a), _directed(a, b)

def cropped(a, b):
    r = compare_contact_masks(a, b)
    return r.prediction_to_reference_px, r.reference_to_prediction_px

def enumeration(a, b):
    a, b = np.argwhere(a), np.argwhere(b)
    d = np.abs(a[:, None, :] - b[None, :, :]).max(axis=2)
    return int(d.min(axis=0).max()), int(d.min(axis=1).max())

def bench(a, b, base, n):
    assert base(a, b) == cropped(a, b)
    funcs = base, cropped
    for f in funcs:
        for _ in range(3):
            f(a, b)
    values = [[], []]
    for k in range(9):
        for i in ([0, 1] if k % 2 == 0 else [1, 0]):
            start = time.process_time_ns()
            for _ in range(n):
                funcs[i](a, b)
            values[i].append((time.process_time_ns()-start)/n/1000)
    return [statistics.median(v) for v in values]

for ar, br in [
    ((320,310,18,24),(326,313,20,20)),
    ((250,250,120,180),(260,280,130,170)),
    ((5,5,20,20),(690,690,20,20)),
    ((10,10,700,700),(20,20,695,695)),
]:
    print(bench(*masks((720,720), ar, br), full, 20))
for shape, ar, br in [
    ((8,8),(2,2,2,2),(4,4,2,2)),
    ((64,64),(15,15,12,12),(18,18,13,13)),
    ((128,128),(40,40,20,20),(42,45,20,20)),
]:
    print(bench(*masks(shape, ar, br), enumeration, 10))
```

Siguiente: referencias de contacto revisadas y predicciones congeladas
mediante canal autorizado, incertidumbre externa y acuerdo de escena.
Sin datos privados, entrenamiento, modelos, nuevos criterios, contratos
o ejecución física; T02–T04 pendientes.
