# TRPPD-H₃ Visualizer

**Página publicada: <https://trppd-h-visualizer.vercel.app/>**

Visualizador web y código de apoyo para el **TRPPD-H₃**: *Traveling Repairman
Problem* con recogidas y entregas y costos de manipulación bajo la Política 3
de Battarra et al. (2010). Un camión con una sola puerta sale del depósito,
entrega mercancía *a* y recoge mercancía *b* en cada cliente, y el objetivo es
minimizar la suma de los tiempos de atención Σ Dᵢ, donde cada cliente se
atiende con la Política 1 o la Política 2 (variable *sᵢ*).

El repositorio reúne todo el flujo:

1. Generar las instancias a partir del banco `e_vigo`.
2. Resolverlas con el modelo (1)–(29) en Gurobi (u otro algoritmo).
3. Ver cada solución en la página: mapa de la ruta, carga del camión en cada
   tramo y tiempos de cada cliente.

## Estructura

```
TRPPD-H Visualizer/
├── trppdh3_formulacion.pdf   formulación del modelo (Tablas 1–3, ecuaciones (1)–(29))
├── papers/                   Battarra et al. (2010)
├── e_vigo/                   banco original: edati.dat (demandas) y ecosti.dat (costos)
├── notebooks/
│   ├── instancias_trppdh3.py crea Instancias/ a partir de e_vigo
│   ├── modelo_trppdh3.py     modelo en Gurobi; guarda las soluciones en Outputs/
│   ├── lote_trppdh3.py       las 4 variantes sobre un banco: lote_trppdh3.py B|E all|N
│   ├── heuristicas_trppdh3.py      base común de las heurísticas de Erdoğan en Python
│   ├── dos_fases_trppdh3.py        heurística de 2 fases
│   ├── ils_heuristico_trppdh3.py   ILS con evaluación heurística
│   ├── ils_exacto_trppdh3.py       ILS con evaluación exacta
│   ├── its_heuristico_trppdh3.py   ITS con evaluación heurística
│   ├── its_exacto_trppdh3.py       ITS con evaluación exacta
│   ├── lote_heuristicas_trppdh3.py las 5 heurísticas con réplicas: lote_heuristicas_trppdh3.py all|N
│   ├── ALNS_exacto.py        ALNS de Hornstra et al. (2020) con evaluación exacta (DP)
│   ├── ALNS_heuristico.py    el mismo ALNS con la evaluación heurística
│   ├── lote_alns_trppdh3.py  los 2 ALNS con réplicas, n = 5 a 200: lote_alns_trppdh3.py all|N
│   ├── script_metaheuristicas.py  ILS, ITS y ALNS con parada en 10 min o 1000 iteraciones
│   └── ejecutables/          N10.bat … N60.bat y all.bat (Battarra y Erdogan)
├── Instancias/               460 instancias JSON: n ∈ {5, …, 60} con h ∈ {0,1; 0,5; 1} y n ∈ {80, …, 200} con h = 20/n
├── Outputs/                  soluciones en formato trppdh3-salida/1 (ver Outputs/README.md)
│   ├── gurobi/{base, explicitacion, latencia, completo}/
│   ├── erdogan/{dos_fases, ils_heuristico, ils_exacto, its_heuristico, its_exacto}/
│   ├── enumeracion/
│   └── resumenes/
├── Paginas Web/
│   ├── Pagina Web 1/         visualizador principal (el que está en Vercel)
│   └── Pagina Web 2/         variante con un diseño más simple
└── Visualizaciones HTML/     páginas explicativas independientes
```

## Instancias

`notebooks/instancias_trppdh3.py` reproduce el banco de pruebas de
Battarra et al. (2010, Sección 5) sobre las instancias euclidianas de
Gendreau, Laporte y Vigo (1999):

- Se toman las 10 instancias de 50 clientes y se conservan los primeros
  n ∈ {5, 10, 15, 20, 25}, como en el paper.
- Las demandas αᵢ (entregas) y βᵢ (recogidas) y la capacidad Q se obtienen
  con la regla (79) del paper.
- El tiempo de manipulación h se divide en descarga y carga:
  uₐ = ℓₐ = u_b = ℓ_b = h/2.
- Como `e_vigo` solo trae la matriz de costos, las coordenadas del mapa se
  recuperan con escalamiento multidimensional clásico.

El banco se amplía a n ∈ {30, 40, 50, 60} de dos maneras, siempre con
h ∈ {0,1; 0,5; 1}:

| Sufijo del archivo | n              | Instancia base de e_vigo | Referencia                         |
|--------------------|----------------|--------------------------|------------------------------------|
| (sin sufijo)       | 30, 40, 50     | 50 clientes              | Battarra et al. (2010)             |
| `_Battarra`        | 60             | 75 clientes              | Battarra et al. (2010)             |
| `_Erdogan`         | 30, 40, 50, 60 | 200 clientes             | Erdoğan et al. (2012, Sección 5)   |

Las instancias de distinto tamaño de e_vigo no comparten clientes, así que el
mapa de una id cambia con la instancia base. Erdoğan et al. usan h = 20/n;
aquí se mantienen los tres valores de h de Battarra.

Para las heurísticas se agregan las instancias grandes de Erdoğan et al. (2012,
Sección 5) tal como las definen ellos: n ∈ {80, 100, 120, 140, 160, 180, 200}
de las instancias de 200 clientes, con un solo h = 20/n (h·n = 20), ids 1–10:
70 instancias `vigo_n<n>_id<id>_h<20/n>_Erdogan.json` (por ejemplo
`vigo_n120_id3_h0.166667_Erdogan.json`). Gurobi no se corre en ellas.

Cada instancia queda en `Instancias/vigo_n<n>_id<id>_h<h>[_<sufijo>].json`.
En `notebooks/modelo_trppdh3.py`, `BANCO` elige el sufijo.

## Modelo en Gurobi

`notebooks/modelo_trppdh3.py` resuelve el modelo (1)–(19) y, de forma
opcional, las restricciones de explicitación de las cargas (20)–(23) y la
desigualdad válida de latencia (24)–(29). Las cuatro combinaciones se guardan
en carpetas distintas:

| Carpeta en `Outputs/gurobi/` | Restricciones |
|---|---|
| `base` | (1)–(19) |
| `explicitacion` | (1)–(19) + (20)–(23) |
| `latencia` | (1)–(19) + (24)–(29) |
| `completo` | (1)–(29) |

Las restricciones (20)–(29) no cambian el óptimo, solo el tiempo de
ejecución y, cuando se alcanza el límite de tiempo, el GAP final; la página
compara ambos en la sección Rendimiento.

La instancia y las variantes se eligen al inicio del archivo (`N`, `ID`, `H`,
`RESTRICCIONES_20_23`, `RESTRICCIONES_24_29`, `LIMITE_TIEMPO`, `HILOS`); `N`,
`ID` y `H` aceptan listas para resolver varias instancias seguidas.

Requiere Python 3 con `numpy` y `gurobipy` (con una licencia de Gurobi válida):

```bash
cd notebooks
python instancias_trppdh3.py   # crea Instancias/ (una sola vez)
python modelo_trppdh3.py       # resuelve y guarda en Outputs/gurobi/
```

### Corridas por lote

`notebooks/lote_trppdh3.py` resuelve las cuatro variantes sobre un banco
completo o sobre algunos n, sin preguntar nada, de modo que se puede dejar
corriendo o lanzar varios procesos en paralelo (uno por n):

```bash
cd notebooks
python lote_trppdh3.py B all   # Battarra: n = 10, 15, 20, 25, 30, 40, 50, 60
python lote_trppdh3.py E 30    # Erdogan, solo n = 30 (también 10,15 o 10-25)
```

Usa 1 hilo y 3 600 s por modelo, y después de cada modelo guarda el JSON y
reescribe `gurobi_battarra.xlsx` o `gurobi_erdogan.xlsx` junto al script. Si se
corta, al volver a ejecutarlo sigue donde quedó. Es autónomo: trae el modelo
dentro y solo necesita la carpeta `Instancias/`.

Hoy `Outputs/` contiene las 30 instancias con n = 5 (cuatro variantes y
enumeración exhaustiva) y las 960 corridas por lote de Battarra n = 10–25 y
Erdogan n = 30–60, resumidas en `Outputs/resumenes/gurobi_resultados.xlsx`
(ver [Outputs/README.md](Outputs/README.md)).

## Heurísticas de Erdoğan et al. (2012)

`Paginas Web/Pagina Web 1/lib/heuristicas.js` adapta al TRPPD-H₃ los métodos de
Erdoğan, Battarra, Laporte y Vigo (2012) para el TSPPD-H:

| Algoritmo | Carpeta en `Outputs/erdogan/` | Qué hace |
|---|---|---|
| 2 fases | `dos_fases` | Ciclo TSP (vecino más cercano + 2-opt + Or-opt) y reubicación del depósito en las n posiciones, en los dos sentidos, evaluadas con el Algoritmo 2.1 adaptado |
| ILS heurístico / exacto | `ils_heuristico`, `ils_exacto` | Algoritmo 4.2 con relocate y 2-opt; los vecinos se evalúan con la heurística lineal o con el DP exacto |
| ITS heurístico / exacto | `its_heuristico`, `its_exacto` | Algoritmo 4.3: ILS con búsqueda tabú en lugar de la búsqueda local |

La adaptación está en los costos: con la ruta fija, el DP de la Sección 2.1
sigue dando la política óptima de cada cliente, pero cada operación pesa por el
número de clientes que retrasa (n − k + 1 antes de la entrega en la posición k,
n − k después). Se comprobó contra las 2¹⁰ políticas de 120 rutas con n = 10.
La evaluación heurística es la de la Sección 2.2 (umbral de recogidas a bordo,
fórmulas (13)–(14)). Se usan los parámetros del artículo: N_iter = 200,
N_rand = 0,1·n, lista tabú de 0,5·n, N*_iter = ⌊√N_iter⌋ y la versión 2dir
(una corrida desde cada sentido del TSP).

Requiere Node.js 20 o superior (las dependencias de la página):

```bash
cd "Paginas Web/Pagina Web 1"
npm run heuristicas -- 10      # también 10,15 · 10-25 · all; --alg, --iter, --banco B|E
```

Cada solución queda en `Outputs/erdogan/<algoritmo>/<instancia>.json` y el
resumen en `Outputs/resumenes/heuristicas_erdogan.csv`, con las medidas de
`lote_trppdh3.py` calculadas contra las cuatro variantes de Gurobi de la misma
instancia: GAP con la mejor cota inferior, GAP sol. entera con la mayor
relajación lineal y desviación respecto del mejor Σ Dᵢ de Gurobi. Con n = 10
los dos ILS llegan al óptimo de Gurobi en las 30 instancias en unos 0,03 s;
con n = 15 igualan la mejor solución de Gurobi (3 600 s) en 29 y la mejoran en
vigo_n15_id3_h1, en 0,1–0,2 s; con n = 20, ILS exacto la iguala en 22 y la
mejora en 8 (hasta 0,8 %), en unos 0,7 s. Desde n = 25 Gurobi termina siempre
por el límite de tiempo y ILS exacto nunca queda peor: mejora su solución en
promedio 0,35 % (n = 25), 0,59 % (30), 3,9 % (40), 10,6 % (50) y 13,9 % (60,
15 instancias), en 3 a 260 s. Las corridas de n ≥ 25 se hicieron con 8 procesos
en paralelo (ver [Outputs/README.md](Outputs/README.md)).

### Versión en Python

`notebooks/` tiene la misma implementación en Python, un archivo por algoritmo
(`dos_fases_trppdh3.py`, `ils_heuristico_trppdh3.py`, `ils_exacto_trppdh3.py`,
`its_heuristico_trppdh3.py`, `its_exacto_trppdh3.py`) más la base común
`heuristicas_trppdh3.py` (evaluaciones exacta y heurística, vecindarios,
perturbación, búsqueda local y tabú). Solo usa la biblioteca estándar:

```bash
cd notebooks
python ils_exacto_trppdh3.py 10                # también 10,15 · 10-25 · all · vigo_n15_id2_h0.5
python its_heuristico_trppdh3.py 30 --banco E --id 1-3 --iter 200 --no-guardar
```

Con la misma semilla (`<instancia>|<algoritmo>`) da las mismas rutas,
políticas, Σ Dᵢ y número de evaluaciones que la versión JavaScript, pero tarda
unas 50 veces más: úsala para leer o modificar los algoritmos, y la de
JavaScript para las corridas grandes. Guarda cada solución en
`notebooks/erdogan/<algoritmo>/<instancia>.json` (formato trppdh3-salida/1, sin
los campos T, D, F y q, que la página recalcula).

### Corridas por lote de las heurísticas (n = 80 a 200)

`notebooks/lote_heuristicas_trppdh3.py` sigue la lógica de `lote_trppdh3.py`
para las 5 heurísticas: un solo archivo autónomo (solo necesita `Instancias/` y
`openpyxl`), sin preguntas, con 10 réplicas por instancia y algoritmo (la réplica
r usa la semilla r), N_iter = 200 y un límite de 1 hora por réplica
(`LIMITE_TIEMPO`; al cortarse informa la mejor ruta que tenía y lo marca en el Excel):

```bash
cd notebooks
python lote_heuristicas_trppdh3.py all        # n = 80, 100, ..., 200 (banco de Erdogan)
python lote_heuristicas_trppdh3.py 80         # solo n = 80 (también 80,100 o 80-120)
python lote_heuristicas_trppdh3.py 200 --alg ils_exacto --replicas 3 --id 1
```

Corre los algoritmos del más barato al más caro y, después de cada réplica,
reescribe `heuristicas_erdogan.xlsx` junto al script (una fila por instancia con
el BKS y el costo promedio y mejor, GAP y tiempos de cada algoritmo; una fila
por réplica; definiciones) y guarda la mejor réplica de cada algoritmo en
`erdogan/<algoritmo>/<instancia>.json`, que la página lee al copiar esa carpeta
a `Outputs/erdogan/`. Se reanuda solo, y varios procesos (uno por algoritmo, n,
id o réplica) pueden escribir el mismo Excel a la vez.

Con la misma semilla da exactamente las mismas rutas, políticas, Σ Dᵢ,
iteraciones y evaluaciones que `npm run heuristicas` (comprobado con 20
corridas de n = 10 y 25). Si NumPy está instalado, el DP exacto usa una versión
vectorizada con idénticos resultados (unas 5 veces más rápida con n = 200).
Solo corre las metaheurísticas: no lee ni usa Gurobi, y su BKS es el mejor
costo de las 5.

Para sumar los resultados a `Outputs/resumenes/gurobi_resultados.xlsx` y a la
página:

1. Copiar `notebooks/erdogan/` sobre `Outputs/erdogan/` (las soluciones).
2. Copiar el o los `heuristicas_erdogan.xlsx` a `Outputs/resumenes/heuristicas/`
   (se aceptan subcarpetas, por ejemplo uno por trabajo del clúster).
3. `python notebooks/excel_resultados_trppdh3.py`: agrega las instancias de
   n = 80 a 200 a todas las hojas, con las columnas de Gurobi vacías (—) y el
   BKS calculado solo con las heurísticas.

## ALNS de Hornstra et al. (2020)

`notebooks/ALNS_exacto.py` y `notebooks/ALNS_heuristico.py` adaptan al
TRPPD-H₃ el *Adaptive Large Neighborhood Search* de Hornstra, Silva,
Roodbergen y Coelho (2020), escrito para el VRPSPD-H (varios vehículos,
objetivo viaje + manipulación). Se mantiene el Algoritmo 1 del paper:
destrucción y reparación elegidas por ruleta, pesos adaptativos, recocido
simulado, búsqueda local al encontrar una nueva mejor solución y al reiniciar
los pesos, con los parámetros de su Sección 6.1. La adaptación:

- Una sola ruta y objetivo Σ Dᵢ; las rutas parciales se evalúan con sus
  clientes (su Σ Dᵢ, su carga inicial y Q).
- Exacto: los operadores evalúan con el DP de Erdoğan et al. (política
  óptima); heurístico: con la regla del umbral, O(n). La solución de cada
  iteración y la final se evalúan siempre con el DP exacto.
- Sin los operadores que necesitan varias rutas (*route removal*, *cross route
  removal*, *inter 2-opt*); el *inter 3-opt* queda como Or-opt dentro de la ruta.
- Parada por tiempo (1 hora por réplica) en vez de 25 000 iteraciones; la
  temperatura baja de forma geométrica con el tiempo, hasta 0,2 % de la inicial.

El detalle está al inicio de `ALNS_exacto.py`. `notebooks/lote_alns_trppdh3.py`
corre los dos sobre las 340 instancias del proyecto (n = 5 a 200), con 10
réplicas (semillas 1 a 10), igual que el lote de las heurísticas:

```bash
cd notebooks
python lote_alns_trppdh3.py all        # n = 5, 10, ..., 60, 80, ..., 200
python lote_alns_trppdh3.py 80         # solo n = 80 (también 80,100 o 80-120)
python lote_alns_trppdh3.py 200 --alg alns_exacto --replicas 3 --id 1
```

Escribe `heuristicas_alns.xlsx` y `alns/<algoritmo>/<instancia>.json` junto al
script. Es autónomo y lleva una copia exacta del núcleo de `ALNS_exacto.py`
(con un tope de iteraciones fijo, los dos archivos dan la misma ruta con la
misma semilla).

Para sumar sus réplicas a `Outputs/resumenes/gurobi_resultados.xlsx`, se copia
`heuristicas_alns.xlsx` a `Outputs/resumenes/heuristicas/` (junto al de las
heurísticas de Erdoğan) y se corre `python notebooks/excel_resultados_trppdh3.py`.
Los 2 ALNS quedan como dos bloques más en Resultados y Resumen, entran en el
BKS y en el verde, y la columna Réplicas de cada bloque dice cuántas hay, porque
mientras el lote sigue corriendo los promedios usan solo las réplicas hechas.
La hoja Definiciones lista las réplicas que faltan por N.

Para la página, `python notebooks/salidas_alns_trppdh3.py` arma
`Outputs/alns/<algoritmo>/<instancia>.json` con la mejor réplica de cada
instancia del mismo Excel (familia `hornstra`; solo escribe si falta el archivo
o la réplica lo mejora). También sirve copiar la carpeta `alns/` que deja el
lote. La página muestra los 2 ALNS en el selector, en la tabla por instancia
(con una marca *r/10* donde faltan réplicas), en el gráfico de tiempo contra n
y en la sección 03.

## Las 6 metaheurísticas con el mismo criterio de parada

`notebooks/script_metaheuristicas.py` corre ILS, ITS y ALNS, cada uno
exacto y heurístico, sobre las mismas 340 instancias y con 10 réplicas. A todas
las detiene lo que pase primero:

- **10 minutos por réplica**, contando la solución inicial.
- **1000 iteraciones del ciclo principal por réplica**:
  - ILS: perturbación y búsqueda local.
  - ITS: perturbación y búsqueda tabú de 14 pasos.
  - ALNS: destruir y reparar.

ILS e ITS parten de las dos soluciones de 2 fases y hacen 500 iteraciones
desde cada una. El tiempo y las iteraciones que no use la primera pasan a la
segunda. En ALNS, la temperatura baja según el tope que esté más cerca de
cumplirse.

```bash
cd notebooks
python script_metaheuristicas.py all        # n = 5, 10, ..., 60, 80, ..., 200
python script_metaheuristicas.py 80         # solo n = 80 (también 80,100 o 80-120)
python script_metaheuristicas.py 200 --alg ils_exacto,alns_exacto --replicas 3 --id 1
python script_metaheuristicas.py 10 --id 1 --replicas 1 --tiempo 5 --iter 50   # prueba corta
```

Es un solo archivo autónomo: para llevarlo al clúster basta copiarlo con
`Instancias/` al lado o una carpeta más arriba, y tener openpyxl. Lleva una
copia exacta del núcleo de `ALNS_exacto.py` y de ILS e ITS de
`lote_heuristicas_trppdh3.py`, así que con la misma semilla y los mismos topes
da las mismas rutas que esos scripts.

Escribe dos cosas junto al script, y el nombre lleva los topes:

- `metaheuristicas_600s_1000it.xlsx`, con las hojas:
  - Resumen, por banco y N.
  - Resultados, una fila por instancia. La BKS es la mejor entre las 6.
  - Réplicas, con las mismas columnas que `heuristicas_alns.xlsx`.
  - Definiciones.
- `metaheuristicas_600s_1000it/<algoritmo>/<instancia>.json`, con la mejor
  réplica de cada metaheurística.

Ese Excel no va en `Outputs/resumenes/heuristicas/`: el Excel general lee todo
lo que hay ahí y lo mezclaría con las corridas de N_iter = 200 o de 1 hora.

## Visualizador web

La **Página Web 1** es la versión publicada en
<https://trppd-h-visualizer.vercel.app/>. Lee todas las soluciones de
`Outputs/` y para cada una muestra:

- el mapa con la ruta y la política de cada cliente,
- la carga del camión tramo a tramo (bloques *w*, *y*, *z*) y lo que entra o
  sale por la puerta,
- un reloj con el tiempo de atención de cada cliente y de qué está hecho,
- la comparación de tiempos de ejecución entre las variantes del modelo,
- la comparación de las heurísticas con Gurobi: tiempo, Σ Dᵢ, GAP, GAP sol.
  entera y desviación.

La página vuelve a recorrer la ruta con la secuencia de la Tabla 3 de la
formulación y compara su resultado con lo que informa el archivo.

Para abrir una solución concreta se usa el parámetro `s`, por ejemplo
<https://trppd-h-visualizer.vercel.app/?s=gurobi/base/vigo_n5_id3_h1.json>.

### Correrla en local

Requiere Node.js 20 o superior.

```bash
cd "Paginas Web/Pagina Web 1"
npm install
npm start
```

Se abre en <http://localhost:3000>. Después de correr un algoritmo basta con
recargar la página para ver las nuevas soluciones.

| Comando | Qué hace |
|---|---|
| `npm start` | servidor en el puerto 3000 (`PORT` para cambiarlo, `OUTPUTS_DIR` para leer otra carpeta) |
| `npm run dev` | igual, reiniciando el servidor al editar `server.js` |
| `npm run verificar` | compara la simulación de la página con cada solución de `Outputs/` |
| `npm run exportar` | genera la versión estática en `dist/` |

La **Página Web 2** tiene la misma funcionalidad con un diseño más simple y
corre en el puerto 3001 (mismos comandos dentro de `Paginas Web/Pagina Web 2`).
Los detalles de cada una están en su propio README y, para la Página 1, en
[DISENO.md](Paginas%20Web/Pagina%20Web%201/DISENO.md).

### Despliegue en Vercel

El proyecto de Vercel usa `Paginas Web/Pagina Web 1` como directorio raíz.
Su `vercel.json` instala con `npm ci`, ejecuta `npm run exportar` y publica
`dist/`, que incluye las soluciones de `Outputs/`. Por eso cualquier solución
nueva aparece en la página publicada al hacer commit y push a `main`.

## Agregar un algoritmo

Cualquier algoritmo puede mostrarse en la página: basta con guardar un JSON
en `Outputs/<algoritmo>/<instancia>.json` con la instancia, la ruta y la
política de cada cliente. La página calcula T, D, F y el objetivo por sí
misma. El formato completo `trppdh3-salida/1` y un ejemplo en Python están en
[Outputs/README.md](Outputs/README.md).

## Visualizaciones HTML

Páginas autocontenidas (se abren directamente en el navegador) que explican
el problema:

- [`presentacion_evigo_trppdh3.html`](Visualizaciones%20HTML/presentacion_evigo_trppdh3.html): de `e_vigo` al TRPPD-H₃.
- [`trppdh3_adaptacion.html`](Visualizaciones%20HTML/trppdh3_adaptacion.html): del TSPPD-H3 al TRPPD-H3.
- [`trppdh3_modelo.html`](Visualizaciones%20HTML/trppdh3_modelo.html): el modelo TRPPD-H3, pieza por pieza.

## Referencias

- Battarra, M., Erdoğan, G., Laporte, G. y Vigo, D. (2010). The Traveling
  Salesman Problem with Pickups, Deliveries, and Handling Costs.
  *Transportation Science*, 44(3), 383–399.
- Erdoğan, G., Battarra, M., Laporte, G. y Vigo, D. (2012). Metaheuristics for
  the traveling salesman problem with pickups, deliveries and handling costs.
  *Computers & Operations Research*, 39(5), 1074–1086.
- Gendreau, M., Laporte, G. y Vigo, D. (1999). Heuristics for the traveling
  salesman problem with pickup and delivery. *Computers & Operations
  Research*, 26(7), 699–714.
- Hornstra, R. P., Silva, A., Roodbergen, K. J. y Coelho, L. C. (2020). The
  vehicle routing problem with simultaneous pickup and delivery and handling
  costs. *Computers & Operations Research*, 115, 104858.
