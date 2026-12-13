// Acceso a las soluciones: API del servidor Node o, en la exportación estática, datos/.
// Cada conjunto de resultados (lib/conjuntos.js) tiene su lista de soluciones y su Excel; sin
// conjuntos (servidor anterior a ellos) se usan /api/salidas y /api/resultados tal cual.
let modo = null;

async function leerJSON(url) {
  const respuesta = await fetch(url, { cache: 'no-store' });
  if (!respuesta.ok) throw new Error(`${url}: ${respuesta.status}`);
  return respuesta.json();
}

const consulta = (conjunto) => (conjunto ? `?conjunto=${encodeURIComponent(conjunto)}` : '');
const carpeta = (conjunto) => (conjunto ? `datos/conjuntos/${encodeURIComponent(conjunto)}/` : 'datos/');

/** Conjuntos de resultados que se pueden elegir ([] si el servidor no los conoce). */
export async function cargarConjuntos() {
  for (const [url, m] of [['api/conjuntos', 'api'], ['datos/conjuntos.json', 'estatico']]) {
    try {
      const { conjuntos } = await leerJSON(url);
      modo = m;
      return conjuntos ?? [];
    } catch {
      // se prueba la siguiente fuente
    }
  }
  return [];
}

/** Soluciones del conjunto (clave de lib/conjuntos.js; null = las que entregue el servidor). */
export async function cargarManifest(conjunto = null) {
  if (modo !== 'estatico') {
    try {
      const { salidas } = await leerJSON(`api/salidas${consulta(conjunto)}`);
      modo = 'api';
      return salidas;
    } catch (error) {
      if (modo === 'api') throw error;
    }
  }
  const { salidas } = await leerJSON(`${carpeta(conjunto)}manifest.json`);
  modo = 'estatico';
  return salidas;
}

/**
 * Resultados por instancia, leídos del Excel del conjunto (lib/resultados.js). Si no se pueden
 * leer, devuelve {error} con la causa para mostrarla en la tabla.
 */
export async function cargarResultados(conjunto = null) {
  if (modo === 'estatico') {
    try {
      return await leerJSON(`${carpeta(conjunto)}resultados.json`);
    } catch (error) {
      return { error: `La versión exportada no trae ${carpeta(conjunto)}resultados.json (${error.message}): vuelve a correr npm run exportar y revisa sus avisos.` };
    }
  }
  let respuesta;
  try {
    respuesta = await fetch(`api/resultados${consulta(conjunto)}`, { cache: 'no-store' });
  } catch (error) {
    return { error: `No se pudo consultar el servidor (${error.message}).` };
  }
  if (respuesta.ok) return respuesta.json();
  // Un servidor iniciado antes de que existiera /api/resultados responde 404: hay que reiniciarlo
  if (respuesta.status === 404 && !conjunto) {
    return { error: 'El servidor que entrega la página no tiene /api/resultados: se inició antes de esta versión. Deténlo y vuelve a correr npm start.' };
  }
  const detalle = await respuesta.json().then((d) => d.error).catch(() => null);
  return { error: detalle ?? `El servidor respondió ${respuesta.status} al pedir /api/resultados.` };
}

export function cargarSalida(archivo) {
  const ruta = archivo.split('/').map(encodeURIComponent).join('/');
  return leerJSON(modo === 'estatico' ? `datos/${ruta}` : `api/salidas/${ruta}`);
}
