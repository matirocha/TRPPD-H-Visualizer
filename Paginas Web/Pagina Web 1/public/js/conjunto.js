// Conjunto de resultados que muestra la página (lib/conjuntos.js en el servidor): qué soluciones
// y qué Excel se leen. main.js lo fija al cargar y al cambiarlo; las secciones toman de aquí los
// textos que dependen de él (criterio de parada, de qué métodos sale la BKS) y el control para
// cambiarlo.
import { el } from './util.js';

let lista = [];
let actual = null;

export function fijarConjuntos(conjuntos, clave) {
  lista = conjuntos;
  actual = conjuntos.find((c) => c.clave === clave) ?? null;
}

export const conjuntoActual = () => actual;
export const conjuntos = () => lista;

/** Texto del conjunto actual (textos de lib/conjuntos.js) o, sin conjuntos, el de siempre. */
export const textoConjunto = (clave, porDefecto) => actual?.textos?.[clave] ?? porDefecto;

/**
 * Control para elegir el conjunto: un segmentado con el nombre corto de cada uno.
 * conDetalle agrega delante el rótulo y debajo qué trae el conjunto elegido.
 */
export function controlConjunto(elegir, { conDetalle = false } = {}) {
  if (lista.length < 2) return [];
  const botones = el('div', { class: 'segmentado conjunto-control__opciones', role: 'group', 'aria-label': 'Conjunto de resultados' },
    lista.map((c) => el('button', {
      type: 'button', 'aria-pressed': String(c === actual), title: `${c.nombre}: ${c.detalle}`,
      onclick: () => c !== actual && elegir(c.clave),
    }, c.corto)));
  if (!conDetalle) return [botones];
  return [
    el('div', { class: 'conjunto-control__fila' },
      el('span', { class: 'conjunto-control__rotulo' }, 'Resultados mostrados'),
      botones),
    actual ? el('p', { class: 'conjunto-control__detalle' }, el('strong', {}, `${actual.nombre}. `), actual.detalle) : null,
  ];
}
