"""Arma Outputs/metaheuristicas_600s_1000it/Resultados_G_MH.xlsx: el mismo libro que
gurobi_resultados.xlsx (Gurobi + heurísticas), con las metaheurísticas de la corrida con parada en
600 s o 1000 iteraciones por réplica, lo que pase primero.

    python excel_resultados_g_mh.py              # escribe Outputs/metaheuristicas_600s_1000it/Resultados_G_MH.xlsx
    python excel_resultados_g_mh.py otro.xlsx    # o lo guarda en otro archivo

Lee
    Outputs/gurobi/<variante>/<instancia>.json                       Gurobi, igual que gurobi_resultados.xlsx
    Outputs/metaheuristicas_600s_1000it/metaheuristicas_600s_1000it.xlsx
                                                                     réplicas de ILS, ITS y ALNS (exacto y
                                                                     heurístico) de esa corrida
    las réplicas de la heurística de 2 fases de gurobi_resultados.xlsx (heuristicas_replicas.csv y
    resumenes/heuristicas/*.xlsx): es determinista y esta corrida no la incluye
y escribe las mismas cinco hojas que excel_resultados_trppdh3.py (Resumen, Resultados, Heurísticas
y metaheurísticas, Detalle y Definiciones), con las mismas columnas y fórmulas. El BKS sale de lo
que hay en este libro: Gurobi, 2 fases y las 6 metaheurísticas de esta corrida.
"""

import json
import os
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment
from openpyxl.workbook.properties import CalcProperties

import excel_resultados_trppdh3 as base
from excel_resultados_trppdh3 import (AMARILLO, ARRIBA, AZUL, BLANCA, HOJA_REP, NEGRITA, TITULO, VERDE,
                                      celda)

CARPETA = base.RAIZ / "Outputs" / "metaheuristicas_600s_1000it"
EXCEL_MH = CARPETA / "metaheuristicas_600s_1000it.xlsx"
DESTINO = CARPETA / "Resultados_G_MH.xlsx"
PARADA = "600 s o 1000 iteraciones por réplica, lo que pase primero"
# Metaheurísticas de esta corrida; la heurística de 2 fases viene de los resultados anteriores
MH = [clave for clave, _, _ in base.ALGORITMOS if clave != "dos_fases"]


def leer_replicas():
    """Réplicas de 2 fases de los resultados anteriores + las de las 6 metaheurísticas de EXCEL_MH."""
    if not EXCEL_MH.is_file():
        sys.exit(f"No está {EXCEL_MH}")
    dos_fases = [f for f in base.leer_replicas() if f["clave"] == "dos_fases"]
    mh = [f for f in base.leer_replicas(base.leer_excel_replicas([EXCEL_MH])) if f["clave"] in MH]
    orden = [a[0] for a in base.ALGORITMOS]
    return sorted(dos_fases + mh, key=lambda f: (f["n"], f["h"], f["id"], f["banco"], orden.index(f["clave"]),
                                                f["replica"]))


def json_distintos(replicas):
    """[(algoritmo, instancia, Σ D del JSON, mejor costo de las réplicas o None)] de los JSON de la
    corrida que no coinciden con sus réplicas del Excel (guardados después de armarlo)."""
    mejor = {}
    for f in replicas:
        k = (f["clave"], f["instancia"])
        if f["costo"] is not None:
            mejor[k] = min(mejor.get(k, float("inf")), f["costo"])
    distintos = []
    for clave in MH:
        for archivo in sorted((CARPETA / clave).glob("*.json")):
            d = json.loads(archivo.read_text(encoding="utf-8"))
            nombre, objetivo = d["instancia"]["nombre"], d["solucion"].get("objetivo")
            m = mejor.get((clave, nombre))
            if objetivo is not None and (m is None or abs(objetivo - m) > 1e-6 * m):
                distintos.append((clave, nombre, objetivo, m))
    return distintos


def lectura(replicas):
    nombres = {clave: nombre for clave, nombre, _ in base.ALGORITMOS}
    hechas = Counter(f["clave"] for f in replicas)
    cortadas = Counter(f["clave"] for f in replicas if f["tiempo_agotado"] == "Sí")
    return [
        "• Mismo libro que gurobi_resultados.xlsx, con las réplicas de ILS, ITS y ALNS (exacto y heurístico) "
        f"reemplazadas por las de la corrida con parada en {PARADA} "
        "(Outputs/metaheuristicas_600s_1000it/metaheuristicas_600s_1000it.xlsx). Gurobi y la heurística de "
        "2 fases son los de los resultados anteriores (2 fases es determinista: su costo no depende de la corrida).",
        "• El BKS sale solo de este libro: las 4 variantes de Gurobi, 2 fases y las 6 metaheurísticas de esta "
        "corrida. No usa las réplicas anteriores (sin límite con N ≤ 60, 1 hora con N ≥ 80 y en ALNS), así que "
        "puede quedar por encima del BKS de gurobi_resultados.xlsx.",
        "• Réplicas cortadas por los 600 s antes de completar las 1000 iteraciones: "
        + "; ".join(f"{nombres[c]} {cortadas[c]} de {hechas[c]}" for c in MH)
        + f" (columna Cortada por tiempo de la hoja {HOJA_REP}).",
        "• Algunas réplicas no se terminaron (columna Réplicas; detalle en Definiciones): los promedios de un "
        "algoritmo usan solo las instancias en que tiene réplicas.",
    ]


def hoja_definiciones(ws, gurobi, replicas, faltan, distintos):
    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["B"].width = 100
    celda(ws, 1, 1, f"TRPPD-H3 · resultados de Gurobi y de las metaheurísticas con parada en {PARADA}", TITULO)
    fechas = sorted(f["fecha"] for c in gurobi.values() for f in c.values() if f["fecha"])
    mh = [f for f in replicas if f["clave"] in MH]
    dos_fases = [f for f in replicas if f["clave"] == "dos_fases"]
    fechas_mh = sorted(f["fecha"] for f in mh if f["fecha"])
    motores = sorted({f["motor"] for f in mh if f["motor"]})
    n_iter = sorted({f["n_iter"] for f in mh if f["n_iter"]})
    n_rep = max((f["replica"] for f in replicas), default=0)
    fmt = lambda d: d.strftime("%Y-%m-%d %H:%M")
    nombres = {clave: nombre for clave, nombre, _ in base.ALGORITMOS}
    num = lambda x: f"{x:,.2f}".replace(",", " ").replace(".", ",")   # 6 754,65
    texto_distintos = "; ".join(
        f"{nombres[c]} {i}: JSON {num(o)}"
        + (f", mejor réplica del Excel {num(m)}" if m is not None else ", sin réplicas en el Excel")
        for c, i, o, m in distintos)
    parametros = [
        ("Corridas de Gurobi", f"{sum(len(c) for c in gurobi.values())} = {len(gurobi)} instancias × 4 variantes "
                               "(las mismas de gurobi_resultados.xlsx)"),
        ("Banco Battarra", "N = 5, 10, 15, 20, 25 (instancias sin sufijo, compartidas con el banco de Erdogan)"),
        ("Banco Erdogan", "N = 30, 40, 50, 60 (instancias con sufijo _Erdogan); N = 80, 100, …, 200 solo con "
                          "heurísticas, h = 20/N como en Erdoğan et al. (2012)"),
        ("ID / h", "1 a 10 / 0,1, 0,5 y 1 (N ≤ 60); h = 20/N (N ≥ 80)"),
        ("Parada de las metaheurísticas", f"{PARADA}. El tiempo cuenta la solución inicial, que se termina aunque "
                                          "pase el plazo. Gurobi: 3 600 s por modelo. 2 fases: sin límite"),
        ("Gurobi", "11.0.0, 1 hilo (clúster, arreglos SLURM 18139548 a 18147117), N = 10 a 60. Las 120 corridas "
                   "de N = 5 son anteriores (29-10-2026) y terminan todas en el óptimo"),
        ("Gurobi corrido entre", f"{fmt(fechas[0])} y {fmt(fechas[-1])}" if fechas else "—"),
        ("JSON de Gurobi", "Outputs/gurobi/<variante>/<instancia>.json"),
        ("Corridas de heurísticas", f"{len(replicas)} = instancias × algoritmos × {n_rep} réplicas: {len(mh)} de "
                                    f"las 6 metaheurísticas de esta corrida y {len(dos_fases)} de la heurística "
                                    "de 2 fases"),
        ("Réplicas", "Corridas independientes del mismo algoritmo sobre la misma instancia; la réplica r usa la "
                     "semilla r (r = 1 a 10). La heurística de 2 fases no usa azar: sus réplicas dan el mismo "
                     "costo y solo sirven para promediar el tiempo."),
        *[(f"Réplicas pendientes · {nombre}", texto) for nombre, texto in faltan],
        ("Iteraciones", f"Tope de {', '.join(map(str, n_iter)) or '1000'} por réplica. ILS: perturbación + "
                        "búsqueda local; ITS: perturbación + búsqueda tabú de 14 pasos (tenencia ⌊0,5·n⌋); ALNS: "
                        "destruir + reparar. ILS e ITS parten de las dos soluciones de 2 fases y hacen 500 desde "
                        "cada una (el tiempo y las iteraciones que sobran de la primera pasan a la segunda)."),
        ("ILS / ITS", "Erdoğan et al. (2012), Algoritmos 4.2 y 4.3, como en lote_heuristicas_trppdh3.py: relocate "
                      "y 2-opt con mejor mejora, N_rand = round(0,1·n) movimientos al azar por perturbación."),
        ("ALNS", "Hornstra et al. (2020), Algoritmo 1, como en lote_alns_trppdh3.py: q al azar entre 10 % y 35 % "
                 "de n, p = 3, σ = (11, 3, 4), reinicio de pesos cada 100 iteraciones. La temperatura baja de T0 "
                 "a 0,2 % de T0 según el tope (tiempo o iteraciones) que esté más cerca de cumplirse."),
        ("Evaluación", "Exacta: DP de Erdoğan et al. (O(n²)). Heurística: regla del umbral (O(n)) para elegir "
                       "vecinos; la solución elegida y la final se evalúan con el DP exacto."),
        ("Metaheurísticas corridas con", ", ".join(motores) or "—"),
        ("Metaheurísticas corridas entre", f"{fmt(fechas_mh[0])} y {fmt(fechas_mh[-1])}" if fechas_mh else "—"),
        ("Heurística de 2 fases", "Réplicas de los resultados anteriores (gurobi_resultados.xlsx): Node.js en el "
                                  "PC del autor con N ≤ 60 (heuristicas_replicas.csv) y Python en el clúster con "
                                  "N ≥ 80 (resumenes/heuristicas/heuristicas_erdogan.xlsx). Es la solución "
                                  "inicial de ILS e ITS; sus tiempos son de esa corrida, no de esta."),
        ("Réplicas leídas de", "Outputs/metaheuristicas_600s_1000it/metaheuristicas_600s_1000it.xlsx (el Excel "
                               "original de la corrida, sin cambios) y, para 2 fases, los mismos archivos que "
                               "gurobi_resultados.xlsx"),
        ("JSON", "Outputs/metaheuristicas_600s_1000it/<algoritmo>/<instancia>.json: la mejor réplica de cada "
                 "metaheurística; 2 fases en Outputs/erdogan/dos_fases/<instancia>.json"),
        *([("JSON más recientes que el Excel", f"{len(distintos)} JSON se guardaron después de armar el Excel de "
                                               "la corrida (réplicas que terminaron más tarde) y no coinciden con "
                                               f"sus réplicas: {texto_distintos}. Este libro usa las réplicas.")]
          if distintos else []),
        ("Generado", datetime.now().replace(microsecond=0)),
    ]
    r = 3
    for nombre, valor in parametros:
        celda(ws, r, 1, nombre, NEGRITA, alineacion=ARRIBA)
        celda(ws, r, 2, valor, formato="yyyy-mm-dd hh:mm" if isinstance(valor, datetime) else None,
              alineacion=Alignment(horizontal="left", vertical="top", wrap_text=True))
        r += 1

    definiciones = [
        ("BKS", "Best known solution de este libro: menor Σ Dᵢ entre la cota superior de las 4 variantes de "
                "Gurobi y el mejor costo (en sus réplicas) de 2 fases y de las 6 metaheurísticas de esta corrida. "
                "Con N ≥ 80 no hay Gurobi."),
        ("Origen BKS", "Métodos que alcanzan el BKS (diferencia relativa ≤ 1E-6); si hay empate se listan todos."),
        ("Costo", "Σ Dᵢ de la mejor solución entera encontrada (ObjVal de Gurobi)."),
        ("Cota inferior", "Mejor cota del branch and cut al terminar (ObjBound)."),
        ("Cota superior", "Valor de la mejor solución entera (ObjVal); coincide con el costo."),
        ("GAP", "(Cota superior − Cota inferior) / Cota superior, el MIPGap de Gurobi. 0 % indica óptimo probado."),
        ("GAP sol. entera", "(Cota superior − BKS) / BKS: cuánto queda la solución de la variante sobre la mejor "
                            "conocida. 0 % = alcanza el BKS."),
        ("Relajación lineal", "Óptimo del modelo con x y s continuas en [0, 1] (hoja Detalle)."),
        ("GAP relajación lineal", "(Costo − Relajación lineal) / Costo (hoja Detalle)."),
        ("Tiempo (s)", "Tiempo de resolución de Gurobi (Runtime), sin contar la construcción del modelo."),
        ("Tiempo total (s)", "Construcción del modelo + resolución + lectura de la solución (hoja Detalle)."),
        ("Nodos", "Nodos explorados por el branch and cut (NodeCount)."),
        ("Estado", "OPTIMAL: óptimo probado. TIME_LIMIT: se alcanzó el límite de tiempo."),
        ("Costo Promedio", "Promedio del Σ Dᵢ de las réplicas del algoritmo (10, o las que haya: columna Réplicas)."),
        ("Mejor Costo", "Menor Σ Dᵢ de sus réplicas."),
        ("GAP Promedio", "(Costo Promedio − BKS) / BKS = promedio de (costo de cada réplica − BKS) / BKS."),
        ("GAP Mejor Costo", "(Mejor Costo − BKS) / BKS."),
        ("Tiempo Promedio (s)", "Tiempo total de la réplica (solución inicial + búsqueda), promedio de sus "
                                "réplicas. Como mucho los 600 s (más la evaluación final)."),
        ("Tiempo prom. mejor solución (s)", f"Hoja Resumen: promedio de Tiempo a la mejor (s) de la hoja {HOJA_REP} "
                                            "en todas las réplicas del algoritmo con ese banco y N. 2 fases no "
                                            "busca después de su solución (—)."),
        ("Réplicas", "Hoja Resultados: réplicas del algoritmo en la instancia (10 previstas). Hoja Resumen: "
                     "réplicas en todas las instancias de ese N (10 × instancias); si son menos, faltan réplicas y "
                     "los promedios usan solo las instancias que las tienen."),
        ("Cortada por tiempo", f"Hoja {HOJA_REP}: Sí si la réplica se detuvo por los 600 s antes de completar las "
                               "1000 iteraciones (ILS e ITS: en al menos uno de los dos sentidos); informa la mejor "
                               "ruta hasta ese momento. 2 fases: —."),
        ("Tiempo Promedio Iteraciones (s)", "Tiempo de búsqueda (sin la solución inicial) dividido por el número de "
                                            "iteraciones hechas, promedio de sus réplicas. 2 fases no itera (—)."),
        ("Tiempo solución inicial (s)", f"Hoja {HOJA_REP}: ILS e ITS parten de la heurística de 2 fases (su "
                                        "tiempo); ALNS, de los clientes en orden al azar, cada uno insertado en su "
                                        "mejor posición factible."),
        ("Iteración de la mejor", f"Hoja {HOJA_REP}: iteración en que se alcanzó por primera vez el costo "
                                  "informado (0 = la solución inicial)."),
        ("Tiempo a la mejor (s)", f"Hoja {HOJA_REP}: segundos desde el inicio hasta esa iteración."),
        ("Costo solución inicial", f"Hoja {HOJA_REP}: Σ Dᵢ de la solución inicial (ILS e ITS: la mejor de las dos "
                                   "de 2 fases; ALNS: la de inserción al azar)."),
        ("Óptimos", "Hoja Resumen: instancias con estado OPTIMAL."),
        ("Alcanza la BKS (veces)", "Hoja Resumen: instancias en que la variante (cota superior) o la heurística "
                                   "(mejor costo) alcanza el BKS; puede haber empates."),
        ("Mejor cota (veces)", "Hoja Resumen: instancias en que la variante logra la mejor cota inferior de las 4."),
    ]
    r += 1
    celda(ws, r, 1, "Columna", BLANCA, relleno=AZUL)
    celda(ws, r, 2, "Definición", BLANCA, relleno=AZUL)
    for nombre, texto in definiciones:
        r += 1
        celda(ws, r, 1, nombre, NEGRITA, alineacion=ARRIBA)
        celda(ws, r, 2, texto, alineacion=ARRIBA)
    r += 2
    celda(ws, r, 1, None, relleno=AMARILLO)
    celda(ws, r, 2, "Corrida de Gurobi que no terminó en el óptimo (límite de tiempo): sus cotas y GAP son los del "
                    "momento en que se detuvo.", alineacion=ARRIBA)
    r += 1
    celda(ws, r, 1, None, relleno=VERDE)
    celda(ws, r, 2, "Hoja Resultados: BKS y su origen (fórmulas), y el bloque de cada variante de Gurobi (cota "
                    "superior) o heurística (mejor réplica) que alcanza el BKS.", alineacion=ARRIBA)


def main():
    gurobi = base.leer_gurobi()
    replicas = leer_replicas()
    base_inst = {n: next(iter(c.values())) for n, c in gurobi.items()}
    for f in replicas:
        base_inst.setdefault(f["instancia"], f)
    instancias = sorted(base_inst, key=lambda n: (base_inst[n]["n"], base_inst[n]["h"], base_inst[n]["id"],
                                                  base_inst[n]["banco"]))
    grupos = sorted({(base_inst[n]["banco"], base_inst[n]["n"]) for n in instancias}, key=lambda g: g[1])
    con_gurobi = {(base_inst[n]["banco"], base_inst[n]["n"]) for n in gurobi}
    mh = [f for f in replicas if f["clave"] in MH]

    wb = Workbook()
    ws_resumen = wb.active
    ws_resumen.title = "Resumen"
    ws_res = wb.create_sheet("Resultados")
    ws_rep = wb.create_sheet(HOJA_REP)
    ws_det = wb.create_sheet("Detalle")
    ws_def = wb.create_sheet("Definiciones")

    fila_de = {n: i for i, n in enumerate(instancias, 3)}
    n_rep = base.hoja_replicas(ws_rep, replicas, fila_de)
    base.hoja_resultados(ws_res, gurobi, base_inst, instancias, n_rep)
    n_det = base.hoja_detalle(ws_det, gurobi, instancias, len(instancias) + 2)
    titulo = (f"TRPPD-H3 · Gurobi 11.0.0, 1 hilo y 3 600 s por modelo · {len(gurobi)} instancias × 4 variantes = "
              f"{n_det - 1} corridas · 6 metaheurísticas con parada en {PARADA} ({len(mh)} réplicas en "
              f"{len(instancias)} instancias) · 2 fases de los resultados anteriores")
    base.hoja_resumen(ws_resumen, grupos, con_gurobi, len(instancias), len(gurobi), n_det, replicas, n_rep,
                      titulo=titulo, lectura=lectura(replicas))
    hoja_definiciones(ws_def, gurobi, replicas, base.pendientes(replicas, base_inst, instancias),
                      json_distintos(replicas))
    wb.calculation = CalcProperties(fullCalcOnLoad=True)

    destino = Path(sys.argv[1]) if len(sys.argv) > 1 else DESTINO
    temporal = destino.with_name(f"{destino.stem}_tmp.xlsx")
    wb.save(temporal)
    try:
        os.replace(temporal, destino)
    except PermissionError:
        sys.exit(f"No se pudo reemplazar {destino} (¿está abierto en Excel?). Quedó en {temporal}")
    hechas = Counter(f["clave"] for f in replicas)
    print(f"{destino}: {len(instancias)} instancias, {len(replicas)} réplicas ("
          + ", ".join(f"{c} {hechas[c]}" for c, _, _ in base.ALGORITMOS) + ")")


if __name__ == "__main__":
    main()
