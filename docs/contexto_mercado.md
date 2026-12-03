# Contexto Mercado Electrico en local y en Streamlit Cloud

La seccion conserva los graficos y controles desarrollados localmente:

- Generacion diaria por tecnologia, con filtros de fechas y tipos de energia.
- Historia mensual del CMg y precio del carbon.
- Historia diaria del CMg y proyecciones CEN.
- Tarjetas y matriz de proyecciones CEN.
- Evolucion de proyecciones por mes objetivo, comparada con el promedio real
  de Mejillones 110 que ya carga la aplicacion desde Supabase o su respaldo.

## Fuentes y cortes de la primera publicacion

Exportacion verificada el 2026-11-13 a partir de los Excel existentes:

| Informacion | Archivo local | Corte disponible |
| --- | --- | --- |
| Generacion por tecnologia | Generación por tipo de tecnologia.xlsx | 2026-03-04 |
| Precio carbon | CM acumulado 2025-2026.xlsx | 2026-03-04 |
| CMg diario y mensual | CM acumulado 2025-2026.xlsx | 2026-09-21 |
| Ultima emision de proyecciones CEN | CM acumulado 2025-2026.xlsx | agosto 2026 |

Las fechas de corte de las fuentes se muestran en cada seccion. Exportar hoy
un archivo no significa que sus datos esten actualizados a hoy.

## Como se publican

Los Excel originales siguen siendo fuentes locales y no se suben a GitHub.
`scripts/export_market_context.py` extrae solamente las tablas necesarias a
`database/market_context/`: tres CSV comprimidos y `metadata.json`.

El exportador verifica los valores tras comprimir y volver a leer los archivos.
El manifiesto registra filas, tamanos, hashes de datos y fuentes y fecha de
exportacion. El lector de la web comprueba esos hashes y cantidades.

Modo por defecto `CONTEXT_DATA_SOURCE=auto`:

- Si ambos Excel estan disponibles, la version local los lee directamente.
- Si no estan, como ocurre en Streamlit Cloud, se usan las tablas publicadas.
- Para probar localmente exactamente los datos publicados, configure
  `CONTEXT_DATA_SOURCE=published`. Tambien se admite `excel` para exigir los originales.

Esto no crea nuevas tablas ni modifica Supabase. Sus costos marginales siguen
actualizandose por el proceso TSV existente. El contexto se renueva por separado.

## Actualizar el contexto

1. Actualice las fuentes que correspondan en la carpeta principal del proyecto:
   - `Generación por tipo de tecnologia.xlsx`: hoja `Hoja1`, con la tabla diaria
     por tecnologia. Si actualiza los datos de origen, actualice tambien la
     tabla dinamica antes de guardar.
   - `CM acumulado 2025-2026.xlsx`: hoja ` CMg Diario`, que contiene el historico
     de CMg, combustibles y la matriz `PROYECCIONES CEN`.
   Puede renovar solo uno de los Excel; el otro conserva su informacion actual.
   Deben permanecer ambos archivos, con sus nombres, hojas y estructura actuales.
   Guarde los libros en Excel despues de actualizar formulas o tablas dinamicas;
   el programa lee los valores guardados, no recalcula Excel.
2. Opcionalmente, compruebe las fuentes sin cambiar los datos publicados:

   ```powershell
   python scripts/export_market_context.py --solo-validar
   ```

3. Haga doble clic en `Actualizar_contexto_web.bat` en la carpeta principal.
   Alternativamente, para exportar y publicar desde PowerShell, desde `main`
   limpio y sincronizado:

   ```powershell
   python scripts/export_market_context.py --publicar
   ```

4. Espere `CONTEXTO EXPORTADO Y VERIFICADO` y `CONTEXTO PUBLICADO EN GITHUB`.
   Recargue Streamlit y revise las fechas de corte de cada seccion. Si el
   despliegue sigue ejecutando la version anterior, reinicie la app desde
   Streamlit Cloud.

La validacion es opcional: la publicacion siempre valida antes de reemplazar
las tablas. `--solo-validar` utiliza una carpeta temporal que se elimina y no
deja cambios pendientes en Git. Sin ninguna opcion, el script exporta a
`database/market_context` solo localmente; si uso ese modo, revise y publique
esos archivos mediante Git antes de volver a utilizar `--publicar`.
El comando con `--publicar` guarda un commit solo de `database/market_context`
y lo envia a `origin/main`. El despliegue recoge las nuevas tablas y la cache
cambia al actualizarse los archivos.

Los Excel originales no se publican. No se descarga informacion nueva del CEN
automaticamente: primero debe actualizar los libros locales. Ejecutar el
proceso con los mismos Excel conserva los mismos cortes de informacion.

## Dos procesos independientes

| Que actualizar | Entrada | Ejecutable | Destino |
| --- | --- | --- | --- |
| Costos marginales de las barras | TSV en `data` | `Actualizar_datos_web.bat` | Supabase y respaldo |
| Contexto Mercado Electrico | Los dos Excel de la carpeta principal | `Actualizar_contexto_web.bat` | Tablas de contexto publicadas en GitHub |

Las comparaciones con el promedio real de Mejillones y el tramo reciente de
CMg mensual leen la serie del reporte actualizado, sin modificarla.

## Actualizar solamente el carbon del grafico mensual

El grafico mensual tiene una serie independiente de cierres diarios de futuros
de carbon Newcastle (NCFMc1), expresada en USD por tonelada. El CMg mensual
se calcula con las observaciones reales de Mejillones 110 en USD/MWh del
reporte (Supabase o su respaldo) desde el primer mes disponible, enero de 2025.
El tramo anterior conserva la fuente historica del Excel y queda identificado
como tal. No se sustituyen meses faltantes del reporte por valores viejos del Excel.
El grafico muestra un solo
eje con promedios mensuales: CMg en rojo y carbon en amarillo discontinuo.
Por defecto conserva los valores originales, con las unidades en la leyenda
y un aviso de que las distancias entre series no representan diferencias de costo.
El selector tambien permite ver indices base 100, tomando el primer mes comun
con valores distintos de cero (enero de 2013 en el historico actual).
No se completan meses sin datos ni se extrapola el CMg hasta la fecha del carbon.

Descargue de Investing.com un CSV con frecuencia diaria y columnas `Date` y
`Price`, conservando el formato original en ingles (fechas mes/dia/ano).
Guarde un unico CSV dentro de `data_cme`, por ejemplo `data_cme/carbon`.
El importador busca tambien en subcarpetas y los archivos originales no se
suben a GitHub. El archivo debe cubrir desde antes del ultimo dato guardado
para no dejar un hueco en el historico.

Desde la carpeta del proyecto:

```powershell
python scripts/update_coal_prices.py --solo-validar
python scripts/update_coal_prices.py --publicar
```

Si hay varios CSV, elija uno expresamente con `--archivo "ruta/al/archivo.csv"`.
La publicacion exige `main` limpio y sincronizado, igual que los otros procesos.

Se respaldan los precios anteriores en `output/processed`. El CSV es la fuente
prioritaria para su ventana de fechas, conservando sesiones de negociacion
sin rellenar fines de semana; el historico fuera de esa ventana se conserva.
El programa informa las coincidencias y revisiones respecto al historico.

Los resultados verificados del carbon quedan en `database/market_context/coal_prices.csv.gz`
y `coal_metadata.json`. Su publicacion no modifica Supabase, la generacion,
las proyecciones ni los valores del CMg. La exportacion general desde Excel
conserva estos dos archivos y no reemplaza la actualizacion del carbon.

Primera importacion: 224 cierres desde 2026-01-02 hasta 2026-11-12; 44 fechas
superpuestas (34 coincidentes y 10 revisadas), mas 180 sesiones nuevas.

La matriz CEN mantiene la misma lectura de la version local: las ultimas 19
filas bajo la cabecera localizada en la hoja ` CMg Diario`. Si cambia la
estructura del Excel, revise el lector antes de publicar otra exportacion.


## Actualizar solamente las proyecciones CEN

La tabla, las tarjetas y el grafico de evolucion usan la matriz del archivo
`data_cme/proyeccion/proyecciones.xlsx`, hoja `proyeccion`, con cabecera
`mes/mes`. Las filas identifican el mes de emision y las columnas, el mes objetivo.
Se conservan los valores completos y las celdas vacias; el encabezado `jul-272`
del archivo recibido se interpreta como `jul-27` sin modificar el Excel.

```powershell
python scripts/update_cen_projections.py --solo-validar
python scripts/update_cen_projections.py --publicar
```

El segundo comando requiere `main` limpio y sincronizado. Guarda respaldo y
publica solo `projections.csv.gz` y el manifiesto de contexto; no actualiza
Supabase, generacion, carbon ni CMg diario. Streamlit lee el CSV publicado,
sin necesitar el Excel en la nube. En modo Excel local y en la exportacion
completa de contexto, el nuevo archivo tiene prioridad sobre la antigua
matriz del libro general si esta disponible.


## Grafico de CMg diario, mensual y proyeccion CEN

Los promedios diarios y mensuales recientes se calculan exclusivamente con
observaciones reales de Mejillones 110 en USD/MWh del reporte. El historico
anterior al primer mes disponible conserva el Excel y se identifica en pantalla.
No se rellenan faltantes recientes con los valores antiguos del Excel.

La linea de proyeccion usa exclusivamente la ultima emision de la tabla CEN.
Comienza en el mes del ultimo CMg definitivo disponible y abarca ese mes y
seis meses mas, independientemente de la fecha del calendario. Por ejemplo,
con datos al 22-11-2026 se proyecta noviembre de 2026 a mayo de 2027;
cuando ingresen datos de diciembre, la ventana avanzara a diciembre-junio.
Los meses sin estimacion quedan vacios, sin recurrir a emisiones anteriores.


## Importar generacion desde la descarga CSV original

Entrada: un CSV en `data_cme/generacion`, separado por punto y coma, con
coma decimal, columnas `Fecha`, `Llave`, `Tipo`, `Subtipo` y `Hora 1` a
`Hora 24`. No hay que convertirlo al formato del antiguo Excel.

La importacion incluye datos hasta el dia anterior a la ejecucion, segun la
fecha de Chile continental (`America/Santiago`). Por ejemplo, el 3 de diciembre
el corte es el 2 de diciembre. Las filas del dia en curso o de fechas futuras
se descartan antes de validar las horas.

```powershell
python scripts/update_generation.py --solo-validar
python scripts/update_generation.py --publicar
```

Por defecto solo valida. Si hay varios archivos, seleccionar uno con
`--archivo "ruta.csv"`. Se suman las horas de cada central por dia y se
agrupan por tecnologia. Se conservan por separado las inyecciones y los
retiros de BESS, incluido el signo negativo de los retiros. Los dias de la
descarga reemplazan la mezcla anterior y el resto del historico se conserva.
Duplicados de Fecha/Llave, valores horarios vacios y tecnologias desconocidas
se rechazan. La validacion informa cada mes incluido: un archivo con eneros
de 2021 a 2026 no contiene los meses intermedios.

La publicacion requiere main limpio y sincronizado, crea respaldo y publica
solo `generation.csv.gz` y el manifiesto. No cambia Supabase, carbon ni
proyecciones. La exportacion completa de contexto sigue usando el Excel
original de generacion; para actualizar desde esta descarga, usar este proceso
independiente y no volver a exportar aquel Excel sin actualizarlo primero.


El grafico de generacion permite elegir una vista por Tipo (BESS, Eolicas,
Geotermica, Hidroelectricas, Solar, Termoelectricas y Sin clasificar) o por
Subtipo. Solo aparece el filtro de la vista elegida. La categoria residual
`-` no se muestra en los filtros ni en las lineas del grafico, aunque se
conserva en los datos fuente. Por Tipo se suman los
subtipos de cada dia; BESS muestra el saldo neto de descarga menos carga.
La jerarquia recupera los grupos de la descarga original para
las categorias ya publicadas. Los identificadores originales se conservan;
las etiquetas visibles aclaran Retiro BESS (carga), Inyeccion BESS (descarga)
y Sin subtipo informado (-). El guion del CSV significa ausencia de un
subtipo adicional; las filas Solar/Eolicas/Geotermica con guion se clasifican
por su Tipo, no en la categoria residual del historico.

El periodo inicial es Historico (todos los datos). El orden de opciones es:
Historico, nombre del ultimo mes disponible, nombre de los dos meses anteriores, Ultimos 30 dias,
Ultimos 7 dias, Personalizado y Todo AAAA por cada ano disponible (descendente).
Mes actual corresponde al mes de la ultima fecha de generacion disponible,
no al calendario. Los ultimos 30/7 dias incluyen exactamente 30/7 dias
calendario contando esa ultima fecha.
Las fechas Desde/Hasta y el rango visible usan dd/mm/yyyy. Los periodos
recientes se calculan desde la ultima fecha de generacion disponible.
