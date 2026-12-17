# Registro temporal de marcas estáticas (offline)

17/12/2026, R2 experimental, sin consumidor de producto. El módulo
`offline_static_registration.fit_static_registration` recibe 6–32 pares de
puntos de imagen con identidad estática aportada por el llamador. Devuelve
transformaciones afín directa/inversa y predicciones/residuos dejando fuera
cada marca (LOO), en píxeles. No detecta marcas, certifica calibración ni
identidad, ni transforma un residuo observado en cota uniforme.

Con X centrada y escalada, G=XᵀX, el ajuste de desplazamientos D utiliza
B=G⁻¹Xᵀ(D−media(D)). La palanca l_i=1/n+x_iᵀG⁻¹x_i permite obtener el
residuo eliminado e_i/(1−l_i) sin n reajustes. Coste O(n), almacenamiento
O(n), matrices de 2×2. Se rechazan duplicados, no finitos, geometría
degenerada, palanca próxima a uno e inversa inestable. El resultado no
acredita un límite de error numérico para toda entrada admitida.

## Diagnóstico DEV de estabilidad de imagen

Una sola cámara, sin nuevas medidas. Originales A/B/C y recepción íntegros.
FFmpeg conserva 277/97/240 PTS nativos y EOF. Gris, ancho 1080; semillas de
marcas estáticas iniciales archivadas, plantilla 27×27, búsqueda ±10 px,
NCC≥0,90, margen≥0,05, exclusión radial 4 px, rechazo de borde; parámetros
exploratorios fijos, no selección en TEST. Se aceptan 5385/6043 pares de
apariencia (2433/846/2106); 658 rechazos por score, no imputados. Cada
fotograma dispone de al menos seis pares aceptados. Los mismos pares
alimentan cuatro alternativas; ninguna usa la marca retenida para ajustar
su posición predicha. Conversión a mm nominales mediante H inicial fija.

| Clip | Fija RMSE / máximo | Traslación RMSE / máximo | Afín RMSE / máximo | Homografía RMSE / máximo |
| --- | --- | --- | --- | --- |
| A | 0,101 / 0,427 | 0,098 / 0,402 | 0,037 / 0,340 | 0,040 / 0,305 |
| B | 0,091 / 0,239 | 0,046 / 0,148 | 0,045 / 0,161 | 0,049 / 0,163 |
| C | 0,537 / 1,336 | 0,614 / 1,357 | 0,125 / 0,488 | 0,114 / 0,458 |

Son residuos descriptivos correlacionados de marcas observadas; no se
acreditan estabilidad física, proyección fuera de las marcas, ni continuidad
de la botella. El afín es una alternativa de bajo coste, no se selecciona
como calibrador. C no se rescata de su oclusión.

7500 predicciones LOO generadas con modelos conocidos, error máximo
0,000068 px (homografía), control de desplazamiento y oclusión de plantilla.
17 focales del nuevo módulo, con 200 conjuntos sintéticos ruidosos y guardias;
reutilización de 614 conjuntos archivados: diferencia máxima de predicciones
6,67e-12 px y de normas 5,52e-12 px frente al reajuste explícito.
Microbenchmark local de siete pases alternados, 614 conjuntos: mediana
0,1087 s módulo completo frente a 0,1921 s reajustes explícitos sin guardias;
primera versión QR fue más lenta (0,2521 s frente a 0,1618 s).
No es rendimiento de vídeo integral ni una garantía entre hosts.

Drivers e informes completos, incluido reloj y rechazos, en el expediente
privado T02; sin imágenes o rutas privadas en Git. La geometría física,
apoyo, continuidad, cota externa y revisión R3 siguen pendientes. No modificar
criterios, TEST/V4/M2, ni el registro de progreso: 8/25 (32 %).
