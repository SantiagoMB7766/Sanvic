# 0032 · Acuerdo conjunto de infraestructura y validación

**Fecha:** 8 de diciembre de 2026. **Decisión:** Miguel Moreno y Santiago aceptaron las nueve recomendaciones del documento `MIGUEL_PENDING_AGREEMENTS.md`, según comunicación expresa de Miguel. El acuerdo fija la dirección y desbloquea prototipos locales sintéticos. Implementación, validación y autorización de uso se registran por separado.

| Ámbito | Recomendación aprobada | Pendiente de concretar |
|---|---|---|
| Cifrado (#93) | Revisar #107 para copias `age`; claves privadas fuera de la instancia; tratar SQLite activa y temporales explícitamente. | Binarios por plataforma y política operativa de la base activa. |
| Custodia (#93) | Acordar responsables e inventario; ensayar pérdida y rotación conservando la lectura de copias vigentes. | Nombres, ubicaciones, retirada y procedimiento real. |
| Compatibilidad (#103) | Matriz verificable de pares con lectura, escritura, retención y auditoría bidireccionales. | Pares validados, semántica y perfil de plataforma. |
| Migraciones (#103) | Barrera de admisión, drenaje y pruebas de fallo. Impedir reversiones si la versión anterior no comprende escrituras posteriores. | Matriz y criterios de fallo por migración. |
| Contratos (#48) | Congelar entradas, salidas y permisos por versión. Decidir explícitamente el acceso web a diagnóstico. | Versiones exactas, permisos técnicos y adaptación con Santiago. |
| Licencia (#58) | Inventariar código, dependencias, binarios, pesos y datos; acordar titularidad y permisos antes de redistribuir. | Derechos efectivos y permisos de redistribución. |
| Distribución (#58) | Mantener ZIP interno y SBOM; definir firma, confianza, canales, soporte y plataformas antes de publicar. | Custodia de firma, canal aprobado, plataformas y soporte. |
| Validación (#51/#52/#57) | Fijar cobertura, falsos positivos, omisiones, latencia y presupuestos antes de ensayar. Separar semántica y operación. | Umbrales, poblaciones y presupuestos concretos. |
| Piloto (#56) | Exigir autorización, privacidad, evento validado, revisión humana, plan de borrado y recuperación, límites y criterios de parada. | Evidencia y autorizaciones de un piloto específico. |

El acuerdo no otorga permisos de redistribución ni autoriza piloto, comercialización, uso de datos reales o cambios unilaterales en interfaces de Santiago.
