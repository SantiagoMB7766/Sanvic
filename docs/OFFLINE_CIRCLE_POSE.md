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

En esta sesión el conector de Drive localizó el expediente privado pero no entregó los JSON individuales de arcos y trazas; no se ejecutó el ensayo de A/B/C ni se calculó un nuevo p real. Próximo paso: recuperar arcos originales y sus asociaciones, formular familia de cónicas admisibles con error de imagen y cámara, contrastar silueta y continuidad para ambas poses y evaluar la posición axial común antes de invocar pivot_excluded. No solicitar nuevas mediciones. 8/25, T02 pendiente; TEST/V4/M2 intactos.
