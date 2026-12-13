// Conjuntos de resultados que la página permite elegir. Cada uno dice qué soluciones de Outputs
// entran (incluir: solo esas carpetas; excluir: todo menos esas) y de qué Excel salen la tabla y
// el gráfico de Rendimiento. Los textos se muestran en la página, donde cada conjunto tiene
// otro criterio de parada. Para agregar un conjunto basta con sumarlo aquí (el primero es el
// que se abre por omisión) y, si es nuevo su carpeta, excluirla en los anteriores.
export const CONJUNTOS = [
  {
    clave: 'anteriores',
    nombre: 'Resultados anteriores',
    corto: 'Anteriores',
    detalle: 'Gurobi, las heurísticas de Erdoğan et al. sin límite de tiempo (n ≤ 60) o con 1 hora por réplica '
      + '(n ≥ 80) y el ALNS de Hornstra et al. con 1 hora por réplica.',
    excluir: ['metaheuristicas_600s_1000it/'],
    excel: 'resumenes/gurobi_resultados.xlsx',
    generador: 'python notebooks/excel_resultados_trppdh3.py',
    textos: {
      bks: 'las 5 heurísticas de Erdoğan et al. (2012) y los 2 ALNS de Hornstra et al. (2020)',
      parada: 'ALNS corre siempre 3 600 s, porque su único criterio de parada es la hora.',
      alMejor: 'en ALNS cuenta cuándo lo encuentra: después sigue buscando hasta los 3 600 s',
      parciales: 'el lote sigue corriendo en el clúster y los promedios usan las que hay',
      heuristicas: 'Se suma el ALNS de Hornstra et al. (2020), con las mismas dos evaluaciones y una hora por réplica.',
    },
  },
  {
    clave: '600s_1000it',
    nombre: 'Metaheurísticas con 600 s o 1000 iteraciones',
    corto: '600 s o 1000 it.',
    detalle: 'ILS, ITS y ALNS (exacto y heurístico) con parada en 600 s o 1000 iteraciones por réplica, lo que '
      + 'pase primero (Python, 10 réplicas). Gurobi y la heurística de 2 fases son los de los resultados anteriores.',
    incluir: ['gurobi/', 'enumeracion/', 'erdogan/dos_fases/', 'metaheuristicas_600s_1000it/'],
    // ILS e ITS también siguen buscando después de su mejor solución (hasta el tope): la sección
    // Heurísticas dice cuándo la encontraron, como con ALNS
    alMejor: true,
    excel: 'metaheuristicas_600s_1000it/Resultados_G_MH.xlsx',
    generador: 'python notebooks/excel_resultados_g_mh.py',
    textos: {
      bks: 'la heurística de 2 fases y las 6 metaheurísticas con parada en 600 s o 1000 iteraciones',
      parada: 'ILS, ITS y ALNS se detienen a los 600 s o al llegar a 1000 iteraciones, lo que pase primero.',
      alMejor: 'en ILS, ITS y ALNS cuenta cuándo lo encuentran: después siguen buscando hasta los 600 s o las 1000 iteraciones',
      parciales: 'no se terminaron todas las réplicas de la corrida y los promedios usan las que hay',
      heuristicas: 'Se suma el ALNS de Hornstra et al. (2020), con las mismas dos evaluaciones. En este conjunto de '
        + 'resultados ILS, ITS y ALNS se detienen a los 600 s o a las 1000 iteraciones por réplica, lo que pase '
        + 'primero (ILS e ITS hacen hasta 500 desde cada solución inicial).',
    },
  },
];

/** Conjunto por su clave; sin clave, el primero. null si la clave no existe. */
export function conjuntoDe(clave) {
  if (clave == null || clave === '') return CONJUNTOS[0];
  return CONJUNTOS.find((c) => c.clave === clave) ?? null;
}

/** ¿Entra el archivo (ruta relativa a Outputs, con /) en el conjunto? */
export function enConjunto(conjunto, archivo) {
  if (conjunto.incluir) return conjunto.incluir.some((p) => archivo.startsWith(p));
  return !(conjunto.excluir ?? []).some((p) => archivo.startsWith(p));
}

/** Lo que la página necesita de cada conjunto. */
export const publico = ({ clave, nombre, corto, detalle, excel, alMejor = false, textos }) =>
  ({ clave, nombre, corto, detalle, excel: `Outputs/${excel}`, alMejor, textos });
