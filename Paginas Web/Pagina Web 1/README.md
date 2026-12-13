# Página Web 1 · Visualizador TRPPD-H₃

Página animada que muestra, para cada solución guardada en
`Outputs/`, el mapa de la ruta, la carga del camión en cada tramo y los tiempos
de atención de cada cliente. La propuesta de diseño está en [DISENO.md](DISENO.md).

## Uso

Requiere Node.js 20 o superior.

```bash
npm install
npm start
```

Abre <http://localhost:3000>. El servidor lee `../../Outputs` (o la carpeta de
la variable `OUTPUTS_DIR`); después de correr un algoritmo, recarga la página
para ver sus soluciones. La tabla y el gráfico de tiempos de la sección
Rendimiento leen el Excel del conjunto de resultados elegido (`/api/resultados`);
al cambiar el Excel basta con recargar.

### Conjuntos de resultados

La página muestra un conjunto de resultados a la vez, definido en
[lib/conjuntos.js](lib/conjuntos.js): qué carpetas de `Outputs` entran y de qué
Excel salen la tabla y el gráfico de Rendimiento. Se elige en la primera fila del
selector de soluciones y bajo la entrada de las secciones Rendimiento y
Heurísticas; el botón de la barra dice cuál se está mostrando. Al cambiarlo se
abre la misma instancia y algoritmo en el otro conjunto, si existe.

| Conjunto | Soluciones | Excel |
|---|---|---|
| Resultados anteriores (`anteriores`, por omisión) | todo `Outputs` menos `metaheuristicas_600s_1000it/` | `resumenes/gurobi_resultados.xlsx` |
| 600 s o 1000 iteraciones (`600s_1000it`) | `gurobi/`, `enumeracion/`, `erdogan/dos_fases/` y `metaheuristicas_600s_1000it/` | `metaheuristicas_600s_1000it/Resultados_G_MH.xlsx` |

`/api/salidas?conjunto=<clave>` y `/api/resultados?conjunto=<clave>` entregan los
de un conjunto (sin `conjunto`, el primero) y `/api/conjuntos` la lista. En la URL,
`?r=600s_1000it` abre ese conjunto. Para agregar otro basta con sumarlo a
`lib/conjuntos.js` (y excluir su carpeta en `anteriores`). `npm start` no se reinicia solo: si se
actualiza `server.js` o `lib/`, hay que detenerlo y volver a iniciarlo. En la versión publicada (Vercel), los cambios en
`Outputs` aparecen al hacer commit y push.

| Comando | Qué hace |
|---|---|
| `npm start` | servidor en el puerto 3000 (`PORT` para cambiarlo) |
| `npm run dev` | igual, reiniciando el servidor al editar `server.js` |
| `npm run verificar` | recorre cada solución de `Outputs` con la simulación de la página y la compara con lo reportado |
| `npm run exportar` | copia la página, sus librerías y las soluciones en `dist/` para un hosting estático, con la lista y los resultados de cada conjunto en `dist/datos/conjuntos/<clave>/` |
| `npm run heuristicas -- <n>` | corre las heurísticas de Erdoğan et al. (2012) adaptadas sobre las instancias con ese n (`10`, `10,15`, `10-25` o `all`) y las guarda en `Outputs/erdogan`; opciones `--alg ils_exacto,its_exacto`, `--iter 200`, `--banco B\|E`, `--id 1-5`. Para repartir un lote en varios procesos se usa `--sin-resumen` en cada uno y al final `npm run heuristicas -- --resumen`, que reescribe `Outputs/resumenes/heuristicas_erdogan.csv` |

La página acepta `?s=<algoritmo>/<instancia>.json` en la URL para abrir una
solución concreta, por ejemplo `?s=gurobi/base/vigo_n5_id3_h1.json` (si es de otro
conjunto de resultados, se abre ese conjunto).
