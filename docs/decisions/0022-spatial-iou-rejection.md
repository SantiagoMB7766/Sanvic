# ADR 0022 — Rechazo temprano en IoU espacial

Comprobar primero las longitudes de intersección. Si alguna no es positiva, el IoU es cero y no hace falta normalizar ni calcular áreas. Para solapes positivos conservar el reescalado por eje, orden aritmético y guardia de subdesbordamiento existentes. Evitar una estructura de indexación o estado entre frames para esta mejora local.

No cambia la interfaz ni el algoritmo de matching. Las referencias omitidas conservan sus FN. Las pruebas usan un oráculo racional independiente y casos extremos; el experimento pareado contra main registra entradas, hashes, CPU, tiempos y memoria Python por separado. Ver [EXPERIMENTO_012.md](../EXPERIMENTO_012.md). Los resultados geométricos no validan calidad neuronal ni reconocimiento de incidentes.
