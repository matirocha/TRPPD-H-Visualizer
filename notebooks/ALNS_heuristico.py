"""ALNS heurístico para el TRPPD-H3 (Hornstra, Silva, Roodbergen y Coelho, 2020, adaptado a Σ D_i).

    python ALNS_heuristico.py 10                       # todas las instancias con n = 10, semilla 1
    python ALNS_heuristico.py 30 --id 1-3 --semilla 2
    python ALNS_heuristico.py vigo_n15_id2_h0.5 --tiempo 60

Es el ALNS de ALNS_exacto.py ("ALNS with heuristic policy", Tabla 6 del paper): los operadores de
destrucción, reparación y búsqueda local evalúan las rutas con la regla del umbral de recogidas a
bordo de Erdoğan et al. (2012), en O(n), en vez del DP exacto en O(n²). Cada solución que resulta
de una iteración, la mejor de cada búsqueda local y la solución final se evalúan con el DP exacto,
así que los costos que se comparan y el que se informa son siempre Σ D_i con las políticas
óptimas de esa ruta. La adaptación al TRPPD-H3 está descrita en ALNS_exacto.py.
"""

from ALNS_exacto import ejecutar

CLAVE = "alns_heuristico"
NOMBRE = "ALNS heurístico · Hornstra et al. (2020)"
EVALUACION = "heuristica"


if __name__ == "__main__":
    ejecutar(CLAVE, NOMBRE, EVALUACION)
