# Reglas para desarrolladores y agentes de IA

1. Leer README, roadmap y docs/COLABORACION.md. Consultar main, issues y PR abiertas; registrar intención, alcance de archivos y rama en la issue antes de editar. No duplicar trabajo activo.
2. Trabajar en ramas feat/, fix/, perf/, docs/ o test/. Abrir PR; se permite fusionar cambios propios cuando CI y reglas de main lo permitan, sin aprobación humana obligatoria. No simular revisiones ni eludir checks. Revalidar base y conflictos antes de integrar; no usar force push, no escribir directamente en main. Si hay conflicto o incertidumbre, preservar ambos cambios y coordinar.
3. Reutilizar funciones existentes, separar responsabilidades, evitar abstracciones prematuras y duplicaciones. Tipar interfaces públicas, documentar contratos y explicar el porqué de decisiones no evidentes.
4. Ejecutar python -m pytest -q y python -m sanvic.cli --seconds 12. Añadir pruebas de errores y límites. No afirmar pruebas no ejecutadas.
5. Medir optimizaciones comparando la misma entrada y hardware. Registrar configuración, versiones, repeticiones e incertidumbre. No confundir memoria de payload con RSS ni tiempo de CPU con energía.
6. Actualizar README cuando cambie el estado, CHANGELOG y documentación técnica. Registrar decisiones en docs/decisions/. Cada PR incluye cambios, pruebas, limitaciones y riesgos. Al terminar, actualizar issue con PR/commit, resultados y siguiente paso. No cerrar tareas de otro agente sin verificar su trabajo.
7. Procesamiento local por defecto, recursos acotados, sin descargas o conexiones implícitas. No subir secretos, grabaciones reales, datos personales ni pesos privados.
8. No implementar identificación biométrica, seguimiento generalizado de personas entre cámaras, riesgo individual por rasgos personales ni sanciones automáticas. Distinguir observación e hipótesis; admitir incertidumbre y revisión humana.
9. No introducir dependencias sin justificar mantenimiento, coste y licencia. No desactivar controles para hacer pasar pruebas.
10. Definición de terminado: código revisable, pruebas pertinentes, documentación al día, sin regresiones conocidas y sin información sensible. Declarar lo no validado.
