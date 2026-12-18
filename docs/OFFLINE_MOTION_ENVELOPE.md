# Envolvente temporal global (DEV, R2)

Extensión de la prueba de velocidad por pares del notebook 02, sin modificar
T01 ni el productor. El escalar x debe representar la misma magnitud física
en todas las muestras, con error externo acotado y una cota absoluta V
de velocidad válida entre ellas. Por ejemplo, extremo superior firmado de
una huella en un dominio calibrado. No se obtiene V a partir de diferencias
observadas ni se certifica identidad, apoyo o continuidad física.

## Cálculo exacto

Para tiempos t_i y bandas cerradas [l_i,u_i], toda trayectoria V-Lipschitz
satisface L(t)=max_i(l_i−V|t−t_i|) <= x(t) <=
U(t)=min_i(u_i+V|t−t_i|). Las envolventes son ellas mismas V-Lipschitz.
Si algún L(t_i)>U(t_i), no existe trayectoria compatible. Si todos los
nodos son consistentes, L y U cumplen todas las bandas; son testigos
de factibilidad y extremos alcanzables. Las dos pasadas de propagación
hacia delante y atrás calculan exactamente L_i y U_i en tiempo lineal.
Dentro de cada intervalo consecutivo de duración dt, los extremos son
(L_i+L_{i+1}−V dt)/2 y (U_i+U_{i+1}+V dt)/2: los conos adyacentes
propagados se encuentran dentro del intervalo. Tomar mínimo y máximo
globales. Se trabaja en enteros µm·ns y solo se construyen dos fracciones.
Memoria O(n) de metadatos acotados a 4096 muestras; no imágenes.

Máximo estrictamente negativo excluye tocar cero para el escalar en
el tramo cubierto. Igualdad permite contacto; máximo positivo no
certifica cruce. Una trayectoria inexistente es incoherencia, no negativo.
Los índices faltantes, banda ausente o salto temporal excesivo devuelven
unobserved; orden inválido se rechaza incluso tras una pérdida. No cubrir
el tiempo anterior/posterior a las muestras ni una oclusión.

## Contrastes

Tres bandas en tiempos 0,1,2 s: [-10,-10], [-100,0], [-100,-100] µm.
Con V=50 µm/s, el primer par permite máximo +20 µm; la trayectoria
global tiene máximo −5 µm y mínimo −105 µm. Con V=60 el máximo es +5.
Otro caso [0,0],[0,100],[100,100] y V=40: ambos pares son factibles pero
la secuencia completa no. Son ejemplos construidos, no resultados del
vídeo B. 5 pruebas focales locales, 400 secuencias aleatorias contrastadas
con oráculo racional de todos los conos y sus intersecciones, monotonía,
pérdidas y PTS mayores que 2^53. compileall correcto. El primer test local
falló por un mínimo esperado de −100 en vez de −105; corregido tras
verificar la excursión posible entre muestras, sin cambiar el algoritmo.
Medianas CPU de siete pasadas, entradas ya construidas: 256 filas 0,2626
ms, 1024 1,1264 ms, 4096 4,6282 ms. No latencia del motor ni comparación
de rendimiento E2E. Suite integral y CI pendientes al publicar.

## Aplicación pendiente a T02

La declaración del operador existente mantiene A/B apoyados y C con
oclusión, pero no aporta tolerancia cuantificada, máximo diámetro
certificado ni cota de velocidad. Los informes R3 existentes acreditan
solo separación descriptiva condicional de imagen. A requiere evidencia
física de región/frontera/calibración e identidad continua; B necesita
además una cota de velocidad del escalar que se pretenda excluir. C
permanece en abstención. No extrapolar el laboratorio a los vídeos ni
usar la declaración o las etiquetas como predictor. Sin nuevos medios,
inferencia, TEST/V4/M2, cambio de criterio ni cierre T02. 8/25.
