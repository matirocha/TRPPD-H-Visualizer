// Servidor del visualizador TRPPD-H3.
//
//   GET /api/conjuntos         conjuntos de resultados que se pueden elegir (lib/conjuntos.js)
//   GET /api/salidas           lista de soluciones del conjunto (?conjunto=<clave>; sin él, el primero)
//   GET /api/salidas/<archivo> contenido de una solución (p. ej. gurobi/base/vigo_n5_id1_h0.5.json)
//   GET /api/resultados        resultados por instancia del Excel del conjunto (?conjunto=<clave>),
//                              p. ej. Outputs/resumenes/gurobi_resultados.xlsx
//
// Los cambios en Outputs se ven al recargar la página.
// Uso: npm start  (PORT y OUTPUTS_DIR son opcionales)
import express from 'express';
import path from 'node:path';
import { CONJUNTOS, conjuntoDe, publico } from './lib/conjuntos.js';
import { OUTPUTS, RAIZ, VENDOR, listarSalidas, resolverSalida } from './lib/salidas.js';
import { calcularResultados } from './lib/resultados.js';

const PUERTO = Number(process.env.PORT ?? 3000);
const app = express();
app.disable('x-powered-by');

/** Conjunto pedido en ?conjunto=; si no existe, responde 404 y devuelve null. */
function conjuntoPedido(req, res) {
  const conjunto = conjuntoDe(typeof req.query.conjunto === 'string' ? req.query.conjunto : null);
  if (!conjunto) res.status(404).json({ error: `No existe el conjunto de resultados «${req.query.conjunto}»` });
  return conjunto;
}

app.get('/api/conjuntos', (_req, res) => {
  res.set('Cache-Control', 'no-store').json({ conjuntos: CONJUNTOS.map(publico) });
});

app.get('/api/salidas', async (req, res, next) => {
  try {
    const conjunto = conjuntoPedido(req, res);
    if (conjunto) res.set('Cache-Control', 'no-store').json({ salidas: await listarSalidas(OUTPUTS, conjunto) });
  } catch (error) {
    next(error);
  }
});

app.get('/api/resultados', async (req, res, next) => {
  try {
    const conjunto = conjuntoPedido(req, res);
    if (conjunto) res.set('Cache-Control', 'no-store').json(await calcularResultados(null, OUTPUTS, conjunto));
  } catch (error) {
    next(error);
  }
});

app.get('/api/salidas/*archivo', (req, res) => {
  const absoluta = resolverSalida(req.params.archivo.join('/'));
  if (!absoluta) return res.status(404).json({ error: 'Archivo no encontrado' });
  res.set('Cache-Control', 'no-store').sendFile(absoluta, (error) => {
    if (error && !res.headersSent) res.status(404).json({ error: 'Archivo no encontrado' });
  });
});

for (const [nombre, carpeta] of Object.entries(VENDOR)) {
  app.use(`/vendor/${nombre}`, express.static(path.join(RAIZ, carpeta), { maxAge: '7d' }));
}
app.use(express.static(path.join(RAIZ, 'public')));

app.use((error, _req, res, _next) => {
  console.error(error);
  res.status(500).json({ error: error.message });
});

app.listen(PUERTO, () => {
  console.log(`Visualizador TRPPD-H3 en http://localhost:${PUERTO}`);
  console.log(`Leyendo soluciones de ${OUTPUTS}`);
  console.log(`Conjuntos de resultados: ${CONJUNTOS.map((c) => c.clave).join(', ')}`);
});
