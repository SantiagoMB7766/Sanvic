# Cotas condicionales de error de contacto y perfil de radios

12/12/2026 · #52 · R2 · base 5a15b907 · RES-S-CONTACT-BOUNDS-20261212

## Alcance

Complementa [el comparador exacto de máscaras](OFFLINE_CONTACT_ERROR.md).
No estima la incertidumbre de la referencia ni confiere evidencia física.
No conecta el productor, no altera umbrales, no aprueba un radio, no abre
particiones selladas y no habilita una escena. Las cotas externas deben
estar justificadas de forma independiente, en la misma métrica, unidades,
coordenadas y para el mismo conjunto de contacto; no se deducen de la
coincidencia entre dos máscaras ni de un score neuronal.

## Cota matemática

Para conjuntos de contacto no vacíos P (predicción), R (referencia) y
T (verdad física expresada en las coordenadas de imagen), se usa la
distancia dirigida de Hausdorff h en norma infinito. El comparador
discreto aporta a = h(P,R) y b = h(R,P) entre centros de píxel.
Se requieren u >= h(R,T) y v >= h(T,R), incluyendo discretización,
error de anotación y cualquier otro error relevante en esa misma métrica.
Estas cotas son entradas externas; si se dispone de valores reales,
deben redondearse conservadoramente hacia arriba antes de usarlas.

Por la desigualdad triangular dirigida:

- h(P,T) <= a+u, y h(T,P) <= v+b.
- a <= h(P,T)+v, y b <= u+h(T,P).

Por tanto, L = max(0,a-v,b-u) y U = max(a+u,b+v) satisfacen
L <= H(P,T) <= U. Si se usa solamente el error simétrico
e = max(u,v), la cota alternativa es [max(0,max(a,b)-e),max(a,b)+e].
La nueva cota está contenida en esa alternativa y puede ser más estrecha.
Ejemplo generado: a=10,b=2,u=1,v=4. Cota simétrica [6,14];
dirigida [6,11]. No se afirma que la cota sea óptima para toda geometría.
No se redondean los resultados: aritmética entera exacta, entradas
0..4095 y suma hasta 8190; no se recorta artificialmente la cota superior
a los límites de una máscara cuando no se ha acreditado el dominio de T.

`bound_contact_error(error, reference)` recibe un ContactMaskError de
#271 y un ReferenceError externo (o None). Devuelve ContactBound.
La ausencia o máscara vacía conserva su estado aunque exista cota de
referencia. Una comparación sin cota de referencia es unbounded_reference,
incluso si a=b=0. No representa cero error. Una cota es condicional para
esa observación, no es un intervalo de confianza ni una certificación
de continuidad, apoyo, calibración o futuras observaciones.

## Perfil diagnóstico

`summarize_contact_bounds` consume un iterable de pares
(grupo, ContactBound), uno por oportunidad predeclarada y alineada.
La procedencia, unicidad y separación de grupos corresponden al llamante.
No adjudica negativos, no fabrica predicciones y no usa referencias como
predicciones. Devuelve el resumen total y los grupos, con 33 radios
enteros de 0 a 32 inclusive (dominio del proveedor actual, no nuevo
criterio de aceptación). Para cada radio r:

- within: U <= r, cumplimiento condicionado a las cotas.
- outside: L > r, incumplimiento condicionado a las cotas.
- indeterminate: L <= r < U.
- missing, empty y unbounded_reference se mantienen por separado.

Las seis categorías suman el número de oportunidades de referencia para
todo r. Un grupo sin comparación mantiene su denominador. No se
selecciona el radio que más favorece el resultado. No se estima cobertura
poblacional a partir de fotogramas correlacionados.

Para cada grupo y total se mantienen dos histogramas de 33 posiciones
para extremos inferiores y superiores; extremos mayores que 32 no se
truncan a 32, simplemente no entran en su histograma. Una suma prefija
de los superiores cuenta within; bounded menos suma prefija de los
inferiores cuenta outside. El resto de intervalos acotados es
indeterminate. Tiempo O(N+K*G) y espacio O(K*G) más resultado, K=33 y
G grupos, sin retener observaciones. El barrido directo de K radios
sobre cada grupo y total cuesta O(K*N), con O(N+K*G) memoria si agrupa
y retiene los resultados. Para K fijo ambos son lineales en N, no se
afirma una mejora de orden asintótico en N por sí solo.

## Evidencia local y reproducibilidad

Linux, Python 3.13.5, OpenCV 4.13.0, NumPy 2.3.5, pytest 9.0.2.
24/24 nuevas pruebas en 0,26 s; compileall aprobado. 3375 ternas
exhaustivas de subconjuntos no vacíos de la cuadrícula 2x2 y 1000 ternas
aleatorias en 64x64 frente a enumeración de pares de puntos independiente.
Comprobación de inclusión de la cota verdadera y dominancia de la cota
simétrica, asimetrías estrictas, casos extremos, valores inválidos,
omisión, referencia sin cota, paridad de perfiles 0..32 y denominadores
por grupo, y composición con el comparador de máscaras de #271.
Blob previo 07acc66d reconstruido localmente y cotejado por git hash-object;
blobs de código/test nuevos 90c9b73e / a34df830. DNS de Git directo impide
checkout global; no se ejecutó el lock, suite integral, CLI, Ruff ni
auditoría local. CI exigida sobre el head publicado. Sin nueva escena,
medio privado, entrenamiento, presupuesto de host ni nueva validación Aorus.

Comparación CPU aislada, ms por resumen total y grupos. Entradas
generadas una vez, paridad completa con barrido directo de las 33
tolerancias, siete bloques alternos por variante, una llamada por bloque,
una comprobación previa por variante, mediana. Se mide solo agregación
de resultados ya calculados, no generación de cotas, imágenes o inferencia.

| Observaciones | Grupos | Barrido directo | Histogramas | Reducción CPU |
|---:|---:|---:|---:|---:|
| 100 | 5 | 0.4307 | 0.0655 | 84.80 % |
| 1000 | 25 | 3.4870 | 0.4347 | 87.53 % |
| 10000 | 100 | 30.2160 | 3.5525 | 88.24 % |
| 10000 | 1000 | 51.7521 | 9.6665 | 81.32 % |
| 100000 | 100 | 290.8642 | 32.2432 | 88.91 % |

Rangos min/max del último perfil: directo 264.2497..303.7666 ms,
histogramas 30.9141..35.5905 ms. No RSS, energía, latencia por frame,
FPS ni generalización al Aorus.

Reproducir desde la raíz en un entorno con pytest y dependencias del
proyecto, usando el oráculo del test:

```python
from random import Random
from statistics import median
from time import process_time_ns
from collections import defaultdict
from runpy import run_path
from sanvic.offline_contact_bounds import ContactBound, summarize_contact_bounds

direct_profile = run_path('tests/test_offline_contact_bounds.py')['direct_profile']

def generate(n, groups):
    rng = Random(52)
    rows = []
    for i in range(n):
        status = rng.randrange(5)
        lo, hi = sorted((rng.randrange(65), rng.randrange(65)))
        b = ContactBound('bounded', lo, hi) if status < 2 else ContactBound(
            ['missing_prediction', 'empty_prediction', 'unbounded_reference'][status-2])
        rows.append((str(i % groups), b))
    return rows

def direct(rows):
    groups = defaultdict(list)
    for g,b in rows:
        groups[g].append(b)
    return direct_profile([b for _,b in rows]), {
        g: direct_profile(bs) for g,bs in groups.items()}

for n,g in [(100,5),(1000,25),(10000,100),(10000,1000),(100000,100)]:
    rows = generate(n,g)
    assert direct(rows)==summarize_contact_bounds(rows)
    times=[[],[]]
    for i in range(7):
        for j in ([0,1] if i%2==0 else [1,0]):
            f=(direct,summarize_contact_bounds)[j]
            start=process_time_ns(); f(rows)
            times[j].append((process_time_ns()-start)/1e6)
    a,b=map(median,times)
    print(n,g,a,b,(1-b/a)*100)
```

Siguiente: evidencia independiente y alineada de contacto, cota externa,
calibración, continuidad y acuerdo de escena. T02–T04 e I02 pendientes,
8/25 sin cambios. No repetir las cinco comprobaciones Aorus ya acreditadas.
