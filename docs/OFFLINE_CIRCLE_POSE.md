# T02: inversión nominal de pose circular libre

Protocolo previo: RES-S-FREE-POSE-18, coordinación 7051a586fffd22d626c88a461eec9d333baa281a. R2 offline; sin uso en el productor ni cambio de criterio.

Un borde circular de radio R proyectado como cónica C y una cámara calibrada K generan el cono Q = Kᵀ C K. En coordenadas de cámara, con signo elegido para que λ1 ≥ λ2 > 0 > λ3, sus dos planos circulares tienen normales no orientadas

n = sqrt((λ1−λ2)/(λ1−λ3)) e1 ± sqrt((λ2−λ3)/(λ1−λ3)) e3.

La restricción de Q al plano tangente es λ2 I. El centro es c = ± R sqrt(−λ1 λ3) Q⁻¹ n, eligiendo la profundidad positiva y comprobando que toda la circunferencia está delante de la cámara. No se presupone verticalidad. La normal de un círculo no orienta el eje de la botella; se conservan ambos signos.

Para el rayo material t r con t ≥ 0, se intersecta ||n × (t r − c)|| ≤ R_material con 0 ≤ ± n·(t r − c) ≤ L. Es una cuadrática escalar. La unión de alternativas por fotograma y su intersección temporal conservan intervalos disjuntos; no se interpolan ausencias. El radio de material es una cota nominal y no necesariamente el radio del borde.

Coste por cónica: una descomposición simétrica de 3×3, dos poses como máximo, memoria constante. La intersección de intervalos ordenados usa dos punteros; su memoria depende del número de componentes supervivientes. No se afirma mejora de rendimiento medido frente a otro método.

Pruebas: 17 focales en entorno local aislado (no el entorno fijado integral); 100 poses sintéticas y cuatro escalas/signos de cónica (400 inversiones, no 400 poses independientes), reproyección de ambas ramas, recuperación de centro y eje, inclusión del testigo axial, ajuste SVD de 24 puntos proyectados independientemente, casos degenerados y ausencia. compileall correcto. Ruff no instalado en el entorno local; suite integral y auditoría pendientes de CI. Reproducción: python -m pytest -q tests/test_offline_circle_pose.py.

## Límites

El inversor requiere una cónica de imagen del borde basal real, no un círculo ajustado imponiendo plano de suelo. Deben conservarse incertidumbre de arco, distorsión e intrínsecos, alternativas de anillo, identidad, continuidad, posición mundial y frontera. Float64 nominal no es aritmética de intervalos ni prueba de exclusión física; la unión permite escoger poses y signos independientemente por cuadro, y no verifica continuidad. No descarta pivote estacionario por sí sola. A156/157 permanecen ambiguos.

El expediente privado se recuperó después de publicar #375, que quedó integrada con CI 12/12. En A101–171 (cadena 867 exploratoria) se obtuvo 51/71 cónicas libres elípticas, 20 huecos y soporte axial común observado vacío en seis cámaras nominales. No se excluye físicamente el movimiento. No se reevaluaron B/C.

## Contraste DEV 18/12

Reserva RES-S-RIM-FULL-18; protocolos b2c3b82a y 20d7dade. Con el código de main 148a523d, SHA y 277 PTS/EOF cotejados, los 71 ROI del arco archivado dieron 71/71 abstenciones tanto con componente individual como con agrupación de fragmentos. Cero elipses con filtros por defecto. No hay datos para ejecutar la inversión en esa rama. Una pasada local de decodificación y ajuste: 3,529 s; medianas por ROI 6,393/18,060 ms, no benchmark de producto.

Contraste alternativo de rigidez de pares de la cadena archivada: retardos 1/5/10/20, 70/64/9/0 pares evaluables de 70/66/61/51. Dos cámaras nominales centrales, ajuste de ocho puntos normalizado y holdout por ID módulo 3, cuatro ramas y profundidades. 66 ramas únicas con ajuste enteramente delante de la cámara por modelo, 62 también en holdout. Dos controles generados recuperan el componente axial verdadero con error <1e-8. En datos reales, medianas de Sampson holdout 1,857/2,012/3,727 px (esquinas), frente a homografía simétrica 0,576/0,797/0,992 px. Las métricas no son equivalentes; los grandes residuos y pobre soporte a largo retardo impiden usar la reconstrucción como exclusión de pivote. Sin escala ni identidad acreditadas. Los drivers exactos, informes por observación y recibos están en el expediente privado. No repetir sin delta.

## Envolvente exterior de incertidumbre axial

RES-S-AXIAL-OUTER-18: módulo offline_axial_outer.py. Para errores externos de centro e_c, eje cordal e_n y seno de ángulo del rayo e_r, material dentro de radio R y p en [0,L], el punto Q verifica ||Q|| ≤ ceil(||C||)+e_c+p+R. Proyectando sobre el plano perpendicular a r se obtiene la condición necesaria d(C±pn,line(r)) ≤ B+Ap con B=R+e_c+e_r(ceil(||C||)+e_c+R), A=e_n+e_r. El techo de la norma se calcula por raíz entera exacta. La desigualdad cuadrática racional se minimiza en extremos y, para convexidad estricta, vértice. Búsqueda binaria sobre prefijos y sufijos de celdas cerradas: O(log N) evaluaciones racionales, O(1) memoria auxiliar (sin contar el coste de los enteros). Conserva ambas orientaciones; se devuelve la envolvente de las celdas que intersectan la relajación, no el conjunto físico exacto ni una interpolación. Conserva tangencias y puede sobrecubrir huecos; incluso con error cero no equivale al cilindro exacto. Los números binarios suministrados se interpretan exactamente; los errores deben venir acotados externamente, no se estiman por residuales.

15 pruebas focales aprobadas tras adaptar los vectores sintéticos NumPy a floats Python explícitos; 600 comparaciones con oráculo exhaustivo y 300 geometrías 3D con ambos signos y monotonía ante ampliación de errores. 250 cuadráticas, 255 celdas, 7 rondas alternadas en RAM, paridad completa; medianas 0,019074 y 0,639252 s (33,51× frente a enumerar celdas), solo núcleo de búsqueda, no ahorro E2E ni Aorus. compileall correcto; sin Ruff ni suite integral ni auditoría locales, CI requerida.

Siguiente paso: construir familias conjuntas de pose a partir de contornos y correspondencias con incertidumbre de reproyección justificada; evaluar p común sin descartar alternativas por el resultado. No hay cotas físicas de entrada certificadas, no se usa el nuevo método para cerrar T02. No pedir nuevas medidas. 8/25, TEST/V4/M2 intactos.
