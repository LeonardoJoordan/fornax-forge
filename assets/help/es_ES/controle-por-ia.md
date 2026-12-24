## Qué es

Al abrir FORNAX, los asistentes y las automatizaciones que se ejecutan en su cuenta de usuario ya pueden operar el programa por un canal local. Usted elige si quiere usar un asistente. FORNAX no inicia ninguno por su cuenta.

## Para qué sirve

Puede pedir a un asistente que elija una plantilla, rellene la tabla, configure la salida y genere el material. También puede seguir el resultado en la propia ventana. La línea de comandos y el servidor MCP permiten crear y cambiar plantillas y generar materiales a partir de archivos incluso con la ventana cerrada.

## Cómo usarlo

1. Abra FORNAX. El registro de procesamiento indica si el canal está activo.
2. Pida la tarea al asistente configurado en este equipo.
3. Siga los cambios en la pantalla. Cerrar FORNAX cierra el canal local.

## Ejemplo de uso

Con una plantilla de certificado abierta, pida al asistente: «ponga en la tabla a los alumnos de esta lista y genere los certificados en PDF agrupado en la carpeta Documentos». Rellena la tabla, elige el formato y la carpeta e inicia la generación. El progreso aparece en la barra y en el registro, como en una generación hecha por usted.

## Consejo

Los programas que se ejecutan en su cuenta pueden consultar la tabla y capturar la ventana sin una autorización por aplicación. Antes de usar un asistente con datos personales, compruebe si envía información a un servicio externo.

Para que la IA ayude sin ver los datos, marque **Configuración → Ocultar la tabla a los asistentes de IA**. Pasa a ver solo los nombres de las columnas, la cantidad de filas y el tamaño de los textos, y sus vistas previas salen con las letras cambiadas y sin fotos. El material generado sale normal.

## Particularidades y límites

- La comunicación es local: nada pasa por internet ni por la red. Solo los programas de su propia cuenta de usuario pueden conectarse.
- Los datos de la tabla siguen **solo en la memoria**, como siempre. El asistente puede leer y rellenar la tabla abierta, pero FORNAX no graba esos datos en el disco.
- Ocultar la tabla vale para lo que la IA pide a FORNAX. Si tiene acceso a los archivos del equipo, aún puede abrir la hoja de cálculo original o los archivos generados.
- Los avisos que normalmente piden confirmación, como generar más de 2.000 elementos o exportar imágenes de una plantilla con enlaces, solo siguen adelante cuando el asistente confirma de forma explícita.
- Una plantilla protegida sigue exigiendo la contraseña para desbloquearse.
- Solo una ventana de FORNAX a la vez puede atender el control por IA.

## Consulte también

- [Barra superior de transformación, guías e historial](help:UI-02).
- [Campos numéricos: escribir, arrastrar y Shift](help:UI-19).
