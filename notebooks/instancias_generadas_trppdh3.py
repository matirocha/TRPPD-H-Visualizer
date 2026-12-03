"""Instancias generadas del TRPPD-H3, independientes del banco e_vigo.

Sirven para ver si los resultados de las metaheurísticas dependen de cómo Battarra et al. (2010)
y Erdoğan et al. (2012) arman sus instancias (mapa de e_vigo, regla (79) de las demandas y los
valores de h). Aquí todo se sortea con una semilla fija:

  - Mapa: depósito y N_BASE clientes con coordenadas uniformes en [0, LADO]²; el costo c_ij es la
    distancia euclidiana redondeada al entero (como en e_vigo), así que c es simétrica.
  - Demandas: alpha_i y beta_i uniformes e independientes en {0, ..., DEMANDA_MAX} (se vuelve a
    sortear si ambas salen 0), en vez de la regla (79), que reparte p'_i según i mod 5.
  - Capacidad: Q = FACTOR_Q · max{Σ alpha, Σ beta} (con FACTOR_Q = 1, la misma definición de
    Battarra et al.).
  - Un solo h para todas las instancias, con u_a = l_a = u_b = l_b = h/2.

Como en Battarra et al. y Erdoğan et al., la instancia de tamaño n toma los primeros n clientes de
la instancia base de su ID, así que el mapa de una ID es el mismo para todos los n.

Cada instancia queda en "Instancias Generadas/gen_n<n>_id<id>_h<h>.json", con los mismos campos
que las de Instancias/ (las lee el visualizador y lote_heuristicas_trppdh3.py).

    python instancias_generadas_trppdh3.py
"""

import json
import math
import random
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
CARPETA = RAIZ / "Instancias Generadas"

# ============================ Parámetros ============================
TAMANOS = (5, 10, 15, 20, 25, 30, 40, 50, 60, 80, 100, 120, 140, 160, 180, 200)
IDS = range(1, 6)
H = 0.5               # un solo valor de h
N_BASE = 200          # clientes de la instancia base de cada ID
LADO = 100            # coordenadas en [0, LADO]²
DEMANDA_MAX = 20      # alpha_i, beta_i en {0, ..., DEMANDA_MAX}
FACTOR_Q = 1.0        # Q = FACTOR_Q · max{Σ alpha, Σ beta}
SEMILLA = 20261129    # la instancia base de la ID k usa la semilla SEMILLA + k
# ====================================================================

ORIGEN = (f"Generada: coordenadas uniformes en [0, {LADO}]², c_ij = distancia euclidiana "
          f"redondeada, alpha_i y beta_i uniformes en {{0, ..., {DEMANDA_MAX}}}, "
          f"Q = {FACTOR_Q:g}·max(Σ alpha, Σ beta), h = {H:g}")


def nombre_instancia(n, id_, h):
    return f"gen_n{n}_id{id_}_h{h:g}"


def instancia_base(id_):
    """Coordenadas (índice 0 = depósito) y demandas de los N_BASE clientes de la ID."""
    azar = random.Random(SEMILLA + id_)
    coords = [[round(azar.uniform(0, LADO), 2), round(azar.uniform(0, LADO), 2)]
              for _ in range(N_BASE + 1)]
    alpha, beta = [0], [0]
    for _ in range(N_BASE):
        a = b = 0
        while a + b == 0:
            a, b = azar.randint(0, DEMANDA_MAX), azar.randint(0, DEMANDA_MAX)
        alpha.append(a)
        beta.append(b)
    return coords, alpha, beta


def generar_instancia(n, id_, h=H, base=None):
    coords, alpha, beta = base or instancia_base(id_)
    coords, alpha, beta = coords[:n + 1], alpha[:n + 1], beta[:n + 1]
    c = [[0 if i == j else int(round(math.dist(p, q))) for j, q in enumerate(coords)]
         for i, p in enumerate(coords)]
    q = FACTOR_Q * max(sum(alpha), sum(beta))
    return {
        "nombre": nombre_instancia(n, id_, h),
        "origen": ORIGEN,
        "n": n,
        "id": id_,
        "h": h,
        "Q": int(q) if float(q).is_integer() else round(q, 6),
        "ua": h / 2, "la": h / 2, "ub": h / 2, "lb": h / 2,
        "alpha": alpha,
        "beta": beta,
        "c": c,
        "coords": coords,
    }


def a_json(inst):
    """JSON legible: un dato por línea y una fila de la matriz c por línea."""
    lineas = []
    for clave, valor in inst.items():
        if clave in ("c", "coords"):
            filas = ",\n    ".join(json.dumps(fila) for fila in valor)
            texto = f"[\n    {filas}\n  ]"
        else:
            texto = json.dumps(valor, ensure_ascii=False)
        lineas.append(f'  "{clave}": {texto}')
    return "{\n" + ",\n".join(lineas) + "\n}\n"


def main():
    CARPETA.mkdir(parents=True, exist_ok=True)
    total = 0
    for id_ in IDS:
        base = instancia_base(id_)
        for n in TAMANOS:
            inst = generar_instancia(n, id_, H, base)
            (CARPETA / f"{inst['nombre']}.json").write_text(a_json(inst), encoding="utf-8")
            total += 1
    print(f"{total} instancias guardadas en {CARPETA}")


if __name__ == "__main__":
    main()
