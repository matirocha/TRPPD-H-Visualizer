# Página Web 1 · Propuesta de diseño

Visualizador de rutas del TRPPD-H₃ (Traveling Repairman Problem con recogidas,
entregas y costos de manipulación bajo la Política 3 de Battarra et al., 2010).

## Concepto

**"Hoja de ruta técnica"**: papel cálido, tinta oscura y datos en monoespaciada,
como un cuaderno de campo de logística. El camión recorre la ruta dos veces,
cada vez con una lente distinta.

1. **Mapa y carga, a la vez** (justo después de la portada): dónde va y cuánto
   tarda cada tramo, y qué lleva dentro y qué entra o sale por la única puerta.
2. **Reloj**: cuánto espera cada cliente y de qué está hecha esa espera.

## Identidad visual

| Uso | Token | Color |
|---|---|---|
| Fondo papel / superficie | `--papel` / `--superficie` | `#f4f0e8` / `#fbf9f5` |
| Tinta / texto secundario | `--tinta` / `--tinta-2` | `#17202a` / `#4d5866` |
| Entregas (mercancía a, bloque y) | `--a` | `#d4891c` ámbar |
| Recogidas al fondo (bloque w) | `--b-fondo` | `#263c7e` índigo oscuro |
| Recogidas junto a la puerta (bloque z) | `--b-puerta` | `#7f95d4` índigo claro |
| u<sub>a</sub> descargar a / ℓ<sub>a</sub> cargar a | `--op-ua` / `--op-la` | `#e5a53f` / `#93590c` |
| u<sub>b</sub> descargar b / ℓ<sub>b</sub> cargar b | `--op-ub` / `--op-lb` | `#7f95d4` / `#263c7e` |
| Viaje c<sub>ij</sub> | `--viaje` | `#a3abb5` |
| Política 1 (s<sub>i</sub> = 1) | `--p1` | `#12867d` verde azulado |
| Política 2 (s<sub>i</sub> = 0) | `--p2` | `#c63f4d` rojo |

Regla: **la mercancía define el tono y la operación la intensidad**. Todo lo
que es *a* es ámbar y todo lo que es *b* es índigo; descargar (u) es claro y
cargar (ℓ) es oscuro. Así las tarjetas u<sub>a</sub> ℓ<sub>a</sub> u<sub>b</sub> ℓ<sub>b</sub> del mapa, los bloques del
camión y los segmentos del reloj se leen con la misma leyenda. Las políticas
usan colores propios (verde azulado / rojo) que no se confunden con la carga.

Tipografía (servida desde `node_modules`, sin internet):
**Fraunces** para títulos, **Inter** para texto e interfaz, **IBM Plex Mono**
para números (con cifras tabulares). Decimales con coma (es-CL).

## Estructura de la página

| # | Sección | Contenido | Animación |
|---|---|---|---|
| 00 | Portada | Título, pregunta del problema y, de fondo, circuitos que cambian: primero la ruta de la instancia, luego los nodos se mueven a posiciones al azar y se traza un recorrido tipo vendedor viajero (vecino más cercano + 2-opt), en bucle | Los nodos se desplazan, el circuito se traza y un marcador lo recorre; paralaje al bajar |
| 01 | Mapa y carga | A la izquierda, nodos con u<sub>a</sub>, ℓ<sub>a</sub>, u<sub>b</sub>, ℓ<sub>b</sub> y arcos con c<sub>ij</sub>; bajo el mapa, el tiempo por cliente; a la derecha, el camión con las unidades en su posición física y los pasos de la Tabla 3. Debajo, barras de carga por tramo vs Q | Reproductor (ver abajo): el camión se mueve en el mapa y cada operación de carga y descarga se anima al mismo tiempo |
| 02 | Rendimiento | Tiempo de ejecución de las cuatro variantes del modelo. Para la instancia mostrada, una lista con una fila por variante: nombre, valor en grande, barra a escala de la mayor, estado (*óptima* o *límite de tiempo*) y cuánto cambia respecto de (1)–(19) («131 veces más rápido», «−1,9 pp»); al lado, puntos y mediana para todas las instancias con el mismo banco y n (sus filas se estiran para llenar la tarjeta). Medida: tiempo, total, nodos B&B, función objetivo, GAP o GAP sol. entera = (cota superior − BKS) / BKS (con límite de tiempo los segundos se igualan y el GAP es lo que las distingue). Debajo, la **comparación por instancia** con los resultados de `Outputs/resumenes/gurobi_resultados.xlsx` (leídos en `lib/resultados.js`): una fila por instancia del n elegido con la BKS (menor Σ D<sub>i</sub> entre la cota superior de las 4 variantes y el mejor costo de las 5 heurísticas de Erdoğan y los 2 ALNS de Hornstra), Gurobi (tiempo, cota superior con *ópt.* o *c.s.*, GAP y GAP sol. entera; mejor de las 4 o la variante elegida) y cada heurística o ALNS (tiempo promedio de sus 10 réplicas y su mejor costo o su costo promedio, con el % sobre la BKS; si una instancia tiene menos réplicas porque el lote sigue corriendo, una marca *r/10* junto al tiempo y una frase en la bajada lo dicen). Selectores de n, h, variante de Gurobi y costo de las heurísticas; la tabla sigue al n de la solución mostrada hasta que se elige otro. El pie da los promedios, cuántas instancias alcanzan la BKS y los óptimos probados. Al final, **tiempo de ejecución según n**: una línea por método (Gurobi, 2 fases, ILS, ITS y ALNS exacto y heurístico; ALNS en magenta, validado con los otros tres tonos) con el tiempo promedio de cada n, en escala logarítmica, con rótulo al final de las líneas que llegan al último n y de Gurobi (las de un lote en curso se leen en la leyenda), con la variante de Gurobi y el h de la tabla, el límite de 3 600 s, el cambio de banco, una franja en el n de la tabla, tooltip por n y los datos en una tabla plegable | Barras que crecen; puntos que aparecen; las líneas se trazan de izquierda a derecha |
| 03 | Heurísticas | Las de Erdoğan et al. (2012) adaptadas (2 fases, ILS e ITS con evaluación exacta o heurística) y el ALNS de Hornstra et al. (2020) (exacto y heurístico, familia `hornstra` en sus JSON de `Outputs/alns/`) frente a Gurobi con su variante más rápida entre las de menor Σ D<sub>i</sub>: los mismos dos gráficos y tabla que Rendimiento, una fila por algoritmo. Medida: tiempo (escala logarítmica, con puntos en vez de barras), función objetivo, GAP, GAP relajación lineal ((Σ D<sub>i</sub> − relajación lineal) / Σ D<sub>i</sub>, antes «GAP sol. entera») o desviación respecto de la mejor solución conocida. ALNS corre siempre la hora completa: la nota dice cuándo encontró su mejor solución (`segundos_mejor`). Debajo, una tarjeta por método (la de ALNS a todo el ancho) | Igual que Rendimiento |
| 04 | El problema | Tres ideas: latencia (Σ D<sub>i</sub>), una sola puerta (LIFO, Figura 1), Política 3 (Tabla 3) | Se construyen al entrar en pantalla |
| 05 | La instancia | Selector (algoritmo, n, id, h), KPIs, tabla de clientes, parámetros, verificación, leyenda | Contadores |
| 06 | Reloj | Línea de tiempo de la ruta con lupa de servicio y barras de espera D<sub>i</sub> por cliente | Sin animaciones de scroll: el cabezal se mueve al elegir una parada |

La sección 01 no depende del scroll: un reproductor sobre la escena tiene
**volver al inicio**, **explicación anterior**, **Iniciar / Pausar / Continuar /
Repetir**, el interruptor **Modo continuo** y una barra de avance (clic o
arrastre para saltar; los puntos son las llegadas a cada cliente).

- Modo continuo apagado (por defecto): el camión se detiene al final de cada
  paso de la Tabla 3 y al final de cada parada (D<sub>i</sub>, F<sub>i</sub>), para leer la
  explicación del panel; **Continuar** sigue hasta la próxima pausa.
- Modo continuo encendido: recorre la ruta completa sin parar.
- Con `prefers-reduced-motion` no hay animación: cada Continuar salta a la
  próxima pausa y el modo continuo avanza una pausa cada 2,5 s.

El mapa tiene **acercar**, **alejar**, **ver todo** y **seguir al camión**: en
escritorio sobre la esquina superior derecha de la lámina (en el margen que deja
para las tarjetas) y en pantallas angostas en la barra, junto a "Arcos". El zoom
cambia el `viewBox` (hasta 4×); con aumento el mapa se arrastra, y el clic que
cierra un arrastre no abre la parada que quedó debajo. Seguir al camión lleva el
aumento a 2,5× como mínimo y centra la vista en el camión en cada cuadro; se
apaga al arrastrar, al volver a 1× o con "ver todo", y se conserva al cambiar de
solución.

**Tiempo por cliente** (bajo el mapa): una fila por cliente en el orden de la
ruta con el viaje c<sub>ij</sub>, u<sub>a</sub>, ℓ<sub>a</sub>, u<sub>b</sub>, ℓ<sub>b</sub>, el tiempo en el cliente (F<sub>i</sub> − T<sub>i</sub>) y el
total (viaje + cliente), más el regreso y las sumas de la ruta. Muestra lo que
lleva cada cliente en el instante del reproductor: la fila del cliente que se
atiende crece en vivo y al final Σ total = instante de regreso. Barras finas:
viaje a escala del tramo más largo y manipulación a escala del mayor F<sub>i</sub> − T<sub>i</sub>.

En escritorio la escena mide el alto de la ventana bajo la barra (mapa y tiempo
por cliente a la izquierda; estado, camión y pasos a la derecha) y al apretar
Iniciar se alinea bajo la barra. En pantallas de menos de 960 px el mapa y el camión se apilan y
el reproductor queda pegado bajo la barra superior.

El selector de soluciones vive en la barra superior (un botón que abre un panel)
y, el mismo panel, en la sección 05. El botón muestra el ID de la instancia, n y
Σ D; el panel abre con esos tres datos en grande (Σ D destacado como función
objetivo) y debajo una fila de botones simples por dimensión: ID (con flechas
anterior/siguiente), banco (Battarra o Erdogan, que con n = 30 a 60 tienen
instancias distintas con el mismo ID, n y h), n, h y algoritmo. El Σ D de cada
opción queda en su tooltip. Al elegir una opción se conserva ese valor aunque
haya que cambiar otra dimensión (el banco Erdogan desde n = 10 lleva a n = 30).
Para el modelo de Gurobi, la última fila tiene dos interruptores que agregan a
(1)–(19) las restricciones (20)–(23) y (24)–(29); con los dos encendidos se ve
el modelo (1)–(29). Se apagan en algoritmos sin variantes (enumeración).

Lo que pide el enunciado y dónde está:

- **Mapa con un nodo por cliente que muestra u<sub>a</sub>, ℓ<sub>a</sub>, u<sub>b</sub>, ℓ<sub>b</sub>** → sección 01. Cada nodo tiene
  una tarjeta 2×2 con los cuatro tiempos. Un control alterna entre el *tiempo
  incurrido* en ese cliente (p. ej. u<sub>a</sub>·α<sub>i</sub>) y el *valor unitario* del parámetro.
- **Tiempo de viaje en cada arco** → etiqueta c<sub>ij</sub> en el punto medio de cada arco.
- **Carga del camión para cada cliente** → sección 01 (camión animado junto al mapa y barras w/y/z).
- **Gráfico del tiempo de cada cliente** → sección 01 (tabla de tiempo por cliente,
  en vivo, con los instantes D<sub>i</sub> y F<sub>i</sub>) y sección 05 (línea de tiempo y espera D<sub>i</sub>).

## Datos

- Las soluciones viven en `Outputs/<algoritmo>/<instancia>.json` (formato
  `trppdh3-salida/1`, descrito en `Outputs/README.md`).
- En local, el servidor (`server.js`, Express) las lista en `/api/salidas`; en
  la versión publicada, `npm run exportar` las copia a `dist/datos/`. En ambos
  casos se leen al cargar la página.
- La comparación por instancia y el tiempo según n de Rendimiento leen el
  Excel de resúmenes, `Outputs/resumenes/gurobi_resultados.xlsx` (hojas
  Resultados y Detalle), con `lib/resultados.js` y un lector de .xlsx sin
  dependencias (`lib/xlsx.js`); el servidor los entrega en `/api/resultados`
  (en la versión publicada, `datos/resultados.json`). Las columnas se ubican
  por sus encabezados. Si el libro trae guardados los valores de sus fórmulas
  (se guardó en Excel) se usan tal cual; si no (lo escribe el script con
  openpyxl, que deja las fórmulas sin resultado), se calculan con las mismas
  fórmulas desde los datos de sus hojas (Resultados y Heurísticas y
  metaheurísticas). Los dos caminos dan los mismos números.
- La página **no confía ciegamente en los números del archivo**: vuelve a
  recorrer la ruta con la secuencia de la Tabla 3 (`public/js/modelo.js`) y
  compara T<sub>i</sub>, D<sub>i</sub>, F<sub>i</sub>, q<sub>i</sub> y Σ D<sub>i</sub> con lo reportado. Las cargas físicas (w, y, z)
  también salen de esa simulación, porque sin (20)–(23) los flujos del modelo
  no son únicos.
- El mapa de la sección 01 no usa coordenadas: ubica el depósito arriba y los
  clientes en un polígono regular, en sentido horario según su número (no según
  el orden de visita). Así cada nodo queda en el mismo lugar en todas las
  soluciones de una instancia y la ruta cruza el polígono en el orden que eligió
  el algoritmo. El largo de los arcos no representa c<sub>ij</sub>; el valor va en cada arco.

## Arquitectura del código

```
Pagina Web 1/
  server.js            Express: estáticos, /api/salidas y /api/resultados
  lib/salidas.js       lectura de Outputs (compartida con los scripts)
  lib/resultados.js    resultados por instancia leídos del Excel: BKS, GAP y réplicas
  lib/xlsx.js          lector mínimo de .xlsx (ZIP + XML), sin dependencias
  lib/heuristicas.js   heurísticas de Erdoğan et al. (2012) adaptadas: DP exacto,
                       evaluación lineal, 2 fases, ILS e ITS (sin DOM ni Node)
  scripts/exportar.js  copia estática en dist/
  scripts/verificar.js simulación JS vs. todas las salidas
  scripts/heuristicas.js corre lib/heuristicas.js y escribe Outputs/erdogan
                       (ALNS se corre en Python: notebooks/lote_alns_trppdh3.py;
                       sus JSON van en Outputs/alns)
  public/
    index.html         esqueleto de secciones
    css/base.css       tokens y componentes comunes (incluye el selector)
    css/<seccion>.css  estilos de cada sección
    css/recorrido.css  acomodo conjunto de mapa, tiempo por cliente y carga
    js/main.js         arranque, sección Instancia
    js/selector.js     selector de soluciones (barra y sección Instancia)
    js/modelo.js       normalización y simulación (Tabla 3)
    js/estado.js       estado compartido (hover, avance del recorrido)
    js/util.js         formato, DOM/SVG, tooltip
    js/intro.js        portada y "El problema"
    js/mapa.js         mapa de la ruta
    js/cronometro.js   tiempo por cliente (sigue estado.avance)
    js/camion.js       carga del camión
    js/tiempos.js      reloj
    js/comparacion.js  gráficos y tabla de comparación por serie (lee el manifest)
    js/rendimiento.js  comparación de las variantes de Gurobi
    js/comparativa.js  tabla por instancia con los resultados del Excel (selectores de n, h, Gurobi y costo)
    js/escalamiento.js tiempo de ejecución según n, una línea por método
    js/heuristicas.js  comparación de las heurísticas y ALNS con Gurobi
```

GSAP 3 (ScrollTrigger, DrawSVG, MotionPath, SplitText, ScrollTo), d3 y KaTeX
se cargan como scripts clásicos desde `node_modules` (`window.gsap`, `window.d3`,
`window.katex`). No hay empaquetador.

### Contrato de los módulos de sección

```js
export function crear(raiz, estado) {
  return {
    render(sim, salida) { /* construye la sección para esta solución */ },
    destruir() { /* revierte animaciones, ScrollTriggers, oyentes y DOM */ },
  };
}
```

- `main.js` llama `destruir()` y luego `render()` cada vez que se elige otra
  solución, y después `ScrollTrigger.refresh()`.
- Todo lo de GSAP se crea dentro de `gsap.context(() => …, raiz)` y se revierte
  con `ctx.revert()` en `destruir()`.
- La barra superior mide 64 px: los pines empiezan en `top top+=64`.
- Resaltado compartido: al pasar sobre un cliente se hace
  `estado.set({ hover: i })` y al salir `estado.set({ hover: null })`; cada vista
  escucha `estado.on('hover', fn)` y marca ese cliente.
- Mapa y carga van juntos: `camion.crear(raiz, estado, { escena, controles, grafico })`
  pone el reproductor en `#recorrido-controles` y las barras en `#carga-grafico`;
  `mapa.crear(raiz, estado, { vinculado: true })` no tiene scroll ni botones de
  avance propios. La carga
  publica en cada actualización `estado.avance = { tramo, viaje, servicio, reloj }`
  y el mapa se ubica en ese punto de su línea; al elegir una parada en el mapa
  se hace `estado.set({ pedirParada: { indice } })` y la carga mueve las dos
  vistas. `estado.modoContinuo` guarda el interruptor entre soluciones.
- Los colores salen siempre de los tokens CSS (clases o `style: { fill: 'var(--a)' }`).
- Las clases de cada sección llevan prefijo (`intro-`, `mapa-`, `crono-`, `camion-`, `tiempos-`, `heur-`);
  los gráficos de `comparacion.js` usan `rend-` en las dos secciones que lo comparten.

### Estructura `sim` (resultado de `simular`)

```text
sim.paradas[k]   una por cliente, en orden de visita:
  cliente, k (1..n), politica (1 = P1, 0 = P2), alpha, beta, desde, c
  salidaPrevia, T, D, F, q, servicio = F - T
  ops[]          pasos de la Tabla 3 presentes: {clave, paso, param, etiqueta,
                 unidades, tasa, inicio, fin, duracion, pilaAntes, pilaDespues, bloques}
  tasa           {ua, la, ub, lb} valores unitarios en ese cliente
  tiempoParam    {ua, la, ub, lb} tiempo incurrido en ese cliente
  unidadesParam  {ua, la, ub, lb} unidades movidas
  llegada/salida {carga: {w, y, z, total}, pila: [{tipo, cliente, unidades}]}
  espera         {total = D, viaje, ua, la, ub, lb} composición acumulada de D_i
sim.arcos[k]     n + 1 tramos: desde, hasta, c, inicio, fin, carga, pila, regreso
sim.objetivo, sim.viaje, sim.regreso, sim.manipulacionAdicional, sim.Q,
sim.cargaInicial, sim.cargaMaxima, sim.politicas, sim.verificacion, sim.avisos
salida.instancia: n, Q, alpha[], beta[], c[][], coords[][], ua[], la[], ub[], lb[]
```

`pila` ordena los bloques desde el frente (F) hasta la puerta (R). En los
bloques `y` el cliente es el destino de la entrega; en `w` y `z`, el cliente
donde se recogió.
