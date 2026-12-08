# Preparación técnica de Sanvic

El perfil sintético permite instalar, admitir eventos, revisar, auditar, hacer copias y restaurar, comprobar salud y gestionar versiones por separado. El [ensayo de una hora](LOCAL_STABILITY_3600.md) apoya este perfil en un host compartido; no mide capacidad de piloto.

| Clase | Qué queda y cuándo termina |
|---|---|
| Independiente de Santiago | Revisar las PR de mantenimiento y copias; verificar recuperación en cada plataforma admitida, integridad SQLite, conservación exacta de escrituras, parada y reproducibilidad. Mantener locks y auditorías. |
| Acuerdos concretos | Custodios y sitios, perfiles criptográficos de largo plazo, retirada y cuota; pares de backend aprobados y procedimiento si no se puede revertir; firma y revocación; contrato de diagnóstico, soporte y plataformas. |
| Motor de IA | Evidencia semántica sobre corpus independiente y autorizado, evento observable validado, omisiones, falsos positivos y calibración. Definir el adaptador y congelar versiones con Santiago. |
| Pruebas físicas | Una cámara autorizada; interrupciones de captura/red y recuperación; RSS, CPU, disco y capacidad en hardware piloto. Reservadas a una fase autorizada. |
| Antes del piloto | Privacidad y autorización, retención y borrado verificables, revisión humana, plan de recuperación y parada, alerta con contexto validado y límites operativos predeclarados. Issues #56 y #57 abiertas. |
| Antes de comercializar | Titularidad/licencias y permisos de redistribución, avisos por binario/plataforma, canal, claves de firma y soporte. Issue #58 abierta, sin release. |
| Opcional | UI de diagnóstico ampliado tras decidir el permiso; ensayos de 8/24 h cuando haya hipótesis y perfil predeclarados. |

El cierre del tramo independiente requiere aceptación de las PR nuevas y casos de fallo reproducibles en macOS/Linux. Llegar a ese punto permite una demostración técnica repetible; no habilita por sí mismo el piloto.
