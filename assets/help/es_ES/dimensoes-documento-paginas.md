## Qué es

Documento → Dimensiones define el ancho An y la altura Al en milímetros. El menú de formatos ofrece A1 a A7, Carta, Tarjeta de visita y Cuadrado (100 × 100 mm), además de Personalizado. Los tres botones de al lado indican orientación vertical, horizontal o formato cuadrado (1:1). Solo uno permanece activo a la vez. El vínculo de proporción mantiene la relación entre ancho y altura. En las páginas comunes, la dimensión es compartida.

## Para qué sirve

Preparar el tamaño físico de la tarjeta, la invitación o el certificado antes de componer el diseño.

## Cómo usarlo

1. Abra Documento y elija un formato en el menú situado encima de las medidas.
2. Use los botones de orientación para intercambiar ancho y altura. Para medidas propias, indique An y Al; el menú pasa a mostrar Personalizado. Mantenga el vínculo activado para conservar la proporción, o desactívelo para cambiar cada lado libremente.
3. Compruebe los objetos y el fondo después del cambio.
4. En plantillas con dos páginas, compruebe también la otra página.

## Ejemplo de uso

Defina 297 × 210 mm para un certificado A4 horizontal antes de organizar el contenido.

## Consejo

La dimensión del documento, el tamaño de la tarjeta dentro del cuadro y la hoja usada en la generación son configuraciones diferentes.

## Particularidades y límites

- La página común acepta de 10 a 10.000 mm (10 metros) en cada campo del editor.
- El límite del área de dibujo no depende de la resolución de salida. Un documento de 3 × 3 metros se puede abrir, editar y guardar aunque la imagen entera no se pueda exportar de una vez.
- La exportación es siempre a **300 PPP**, para que las medidas de la plantilla salgan exactas. Un círculo de 12 cm sale con 12 cm. El programa nunca baja la resolución para que la imagen quepa en la memoria.
- Antes de generar, el programa comprueba la memoria libre del equipo. Cada imagen a 300 PPP ocupa cerca de 35 MB en un A4 y cerca de 560 MB en un documento de 1 × 1 m, y la generación puede usar más de una a la vez. Las tarjetas y los documentos de hasta A4 caben con holgura incluso en equipos antiguos. En Elementos por hoja y Mosaico, la comprobación se hace por hoja. Las vistas previas son reducidas y no representan la calidad final.
- Una imagen tiene como máximo **32.760 píxeles por lado**, cerca de 2,77 m a 300 PPP. Un documento de 3 × 3 m debe dividirse en Mosaico para exportarlo como imagen.
- Los PDF separados y agrupados de páginas comunes siguen conteniendo imágenes, sin cambio a texto vectorial. Una página PDF acepta hasta 5 metros por lado; los documentos mayores deben dividirse en mosaico. El PDF del organigrama y del mosaico conserva el dibujo directo existente: la comprobación de memoria vale para las imágenes, no para una página vectorial sin un mapa de bits entero.
- Para imprimir con las medidas previstas, use tamaño real/100%. PNG y JPEG registran la densidad en los metadatos, que el lector debe respetar; hay pequeñas tolerancias de redondeo, sobre todo en JPEG. El PDF registra el tamaño de la página en milímetros y corrige el redondeo de Qt.
- Si falta memoria, el aviso muestra cuánta necesita la imagen y cuánta está libre. Cierre otros programas e inténtelo de nuevo, o elija **Mosaico** en **Archivo → Configurar salida**: la imagen se divide en hojas y las medidas siguen siendo exactas. Los errores también aparecen en un aviso, aunque el registro esté oculto.
- Cambiar la página no ajusta automáticamente el tamaño de los textos y las imágenes libres.
- Cambiar la orientación también conserva las posiciones de los objetos; compruebe la composición después del cambio.
- El formato y la orientación forman parte de Deshacer y Rehacer. En páginas cuadradas, 1:1 está activo y los botones vertical y horizontal quedan deshabilitados. En páginas rectangulares, 1:1 queda deshabilitado y la orientación correspondiente permanece activa. Hacer clic en el botón ya activo no lo desmarca; 1:1 indica la proporción actual y no convierte una página rectangular en cuadrada.
- En la página Organigrama, estos controles quedan deshabilitados: las dimensiones del cuadro se calculan a partir de su contenido. Vuelva a la Página 1 para cambiar el tamaño de la tarjeta.
- El fondo vinculado acompaña la página.
- Al cambiar la proporción de la Página 1, la altura de las tarjetas del organigrama se vuelve a calcular a partir de su ancho.

## Consulte también

- [Página 1 como plantilla de tarjeta del organigrama](help:DOC-18).
- [Ancho de la tarjeta en milímetros](help:BLO-11).
- [Diferencia entre el tamaño de la tarjeta, del cuadro y de la hoja de impresión](help:QUA-11).
- [Contorno interno del fondo y vínculo con las dimensiones de la página](help:FOR-30).
