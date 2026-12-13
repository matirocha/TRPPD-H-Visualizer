// Copia la página, sus dependencias y las soluciones de Outputs en dist/, para
// publicarla en cualquier hosting estático (GitHub Pages, Netlify, etc.).
// La página busca primero /api/conjuntos y, si no existe, datos/conjuntos.json; con cada conjunto
// de resultados (lib/conjuntos.js) lee datos/conjuntos/<clave>/manifest.json y resultados.json en
// lugar de /api/salidas y /api/resultados. datos/manifest.json y datos/resultados.json son los del
// primer conjunto, para una página anterior a los conjuntos.
//
// Uso: npm run exportar [-- carpeta_destino]
import { cp, mkdir, rm, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { CONJUNTOS, publico } from '../lib/conjuntos.js';
import { OUTPUTS, RAIZ, VENDOR, listarSalidas, resolverSalida } from '../lib/salidas.js';
import { calcularResultados } from '../lib/resultados.js';

const destino = path.resolve(process.argv[2] ?? path.join(RAIZ, 'dist'));

const porConjunto = [];
for (const conjunto of CONJUNTOS) porConjunto.push({ conjunto, salidas: await listarSalidas(OUTPUTS, conjunto) });

// Sin soluciones la página publicada quedaría vacía: mejor que el build falle.
if (!porConjunto[0].salidas.length) {
  console.error(`No se encontraron soluciones en ${OUTPUTS}.`);
  console.error('En Vercel, activa "Include files outside the root directory in the Build Step" '
    + '(Settings → Build and Deployment → Root Directory), o define OUTPUTS_DIR.');
  process.exit(1);
}

await rm(destino, { recursive: true, force: true });
await cp(path.join(RAIZ, 'public'), destino, { recursive: true });
for (const [nombre, carpeta] of Object.entries(VENDOR)) {
  await cp(path.join(RAIZ, carpeta), path.join(destino, 'vendor', nombre), {
    recursive: true,
    filter: (origen) => !/\.(map|ts|scss|md)$/.test(origen),
  });
}

// Soluciones: las de todos los conjuntos, cada una una vez (Gurobi está en varios)
const datos = path.join(destino, 'datos');
await mkdir(datos, { recursive: true });
const archivos = new Set(porConjunto.flatMap(({ salidas }) => salidas.map((s) => s.archivo)));
for (const archivo of archivos) {
  const salida = path.join(datos, archivo);
  await mkdir(path.dirname(salida), { recursive: true });
  await cp(resolverSalida(archivo), salida);
}
await writeFile(path.join(datos, 'conjuntos.json'), JSON.stringify({ conjuntos: CONJUNTOS.map(publico) }, null, 2));

// Manifest y resultados del Excel de cada conjunto: si el Excel no se puede leer, la página igual
// se publica y la tabla de Rendimiento explica qué falta
for (const [i, { conjunto, salidas }] of porConjunto.entries()) {
  const carpeta = path.join(datos, 'conjuntos', conjunto.clave);
  await mkdir(carpeta, { recursive: true });
  const manifest = JSON.stringify({ salidas }, null, 2);
  await writeFile(path.join(carpeta, 'manifest.json'), manifest);
  if (i === 0) await writeFile(path.join(datos, 'manifest.json'), manifest);
  let resultados = null;
  try {
    resultados = JSON.stringify(await calcularResultados(salidas, OUTPUTS, conjunto));
    await writeFile(path.join(carpeta, 'resultados.json'), resultados);
    if (i === 0) await writeFile(path.join(datos, 'resultados.json'), resultados);
  } catch (error) {
    console.warn(`Aviso: ${conjunto.clave} sin resultados.json. ${error.message}`);
  }
  console.log(`${conjunto.clave}: ${salidas.length} soluciones${resultados ? `, resultados de Outputs/${conjunto.excel}` : ''}`);
}

console.log(`${archivos.size} soluciones de ${OUTPUTS} exportadas a ${destino}`);
