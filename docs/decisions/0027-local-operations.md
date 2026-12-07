# 0027 · Operación aislada de la consola sintética

La [issue #83](https://github.com/SantiagoMB7766/Sanvic/issues/83) añade una entrada local en `sanvic.local_ops`, con supervisor POSIX y un directorio privado por instancia. Reutiliza ambos locks, el aprovisionamiento y los límites del backend y el proxy Vite existente. Los ficheros de estado sirven para mostrar diagnósticos; la parada se solicita mediante un fichero y cada guardián administra el proceso que él mismo arrancó. Esto evita confiar en un PID persistido para enviar señales y permite limpiar el par si desaparece el supervisor.

Se conservan los contratos HTTP y la separación de permisos. La instalación, recuperación y medición se acotan a datos sintéticos y loopback. Los ensayos no sustituyen #52, el piloto #56, la capacidad real #57 ni los criterios comerciales #58. Límites, comandos y parámetros en [Operación local](../LOCAL_OPS.md).
