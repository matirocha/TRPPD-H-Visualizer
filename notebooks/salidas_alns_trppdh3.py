"""Arma Outputs/alns/<algoritmo>/<instancia>.json (la mejor réplica) desde heuristicas_alns.xlsx.

    python salidas_alns_trppdh3.py                  # lee Outputs/resumenes/heuristicas/heuristicas_alns.xlsx
    python salidas_alns_trppdh3.py otro.xlsx        # u otro Excel de lote_alns_trppdh3.py

Sirve cuando del clúster llega solo el Excel: lote_alns_trppdh3.py también escribe estos JSON en
notebooks/alns/, y si se tiene esa carpeta basta con copiarla sobre Outputs/alns/ (trae además
las mejoras y los usos de cada operador, que el Excel no guarda).

De cada réplica usa Instancia, Algoritmo, Réplica, Costo, Ruta y Política; los datos de la
instancia salen de Instancias/. Tiempos, iteraciones y evaluaciones son informativos. Escribe un
JSON solo si no existe o si la réplica lo mejora, así que no pisa uno igual o mejor.
Después conviene revisarlos con la página: cd "Paginas Web/Pagina Web 1" && npm run verificar
"""

import json
import math
import os
import sys
from pathlib import Path

from openpyxl import load_workbook

import lote_alns_trppdh3 as A   # encabezados, nombres de los algoritmos y parámetros del ALNS

RAIZ = Path(__file__).resolve().parent.parent
EXCEL = RAIZ / "Outputs" / "resumenes" / "heuristicas" / "heuristicas_alns.xlsx"
DESTINO = RAIZ / "Outputs" / "alns"
INSTANCIAS = RAIZ / "Instancias"


def mejores_replicas(excel):
    """{(instancia, algoritmo): fila} con la réplica de menor costo (a igual costo, la de menor número)."""
    claves = {encabezado: clave for clave, encabezado, _, _ in A.COLUMNAS}
    wb = load_workbook(excel, read_only=True)
    try:
        filas = wb[A.HOJA_REPLICAS].iter_rows(values_only=True)
        encabezados = [claves.get(e) for e in next(filas)]
        mejores = {}
        for valores in filas:
            f = {k: v for k, v in zip(encabezados, valores) if k}
            if not f.get("instancia"):
                continue
            clave = (f["instancia"], f["algoritmo"])
            if clave not in mejores or (f["costo"], f["replica"]) < (mejores[clave]["costo"], mejores[clave]["replica"]):
                mejores[clave] = f
    finally:
        wb.close()
    return mejores


def salida(f, inst, excel):
    ruta = [int(x) for x in str(f["ruta"]).split("-")]
    clientes = ruta[1:-1]
    politica = str(f["politica"])
    if ruta[0] != 0 or ruta[-1] != 0 or sorted(clientes) != list(range(1, inst["n"] + 1)):
        raise ValueError(f"{inst['nombre']}: la ruta no visita una vez a cada cliente")
    if len(politica) != len(clientes) or not set(politica) <= {"0", "1"}:
        raise ValueError(f"{inst['nombre']}: la política no tiene un 0 o 1 por cliente")
    n, alg = inst["n"], A.ALGORITMOS[f["algoritmo"]]
    q_min = max(1, math.floor(A.Q_MIN * n + 0.5))
    q_max = max(q_min, math.floor(A.Q_MAX * n + 0.5))
    t0 = A.PEOR_INICIAL * f["inicial"] / math.log(1 / A.PROB_INICIAL) if f.get("inicial") else None
    return {
        "formato": A.FORMATO,
        "generado": f["fecha"].isoformat(timespec="seconds"),
        "algoritmo": {
            "clave": f["algoritmo"],
            "nombre": alg["nombre"],
            "parametros": {
                "familia": "hornstra", "evaluacion": alg["evaluacion"], "metodo": "alns",
                "semilla": f["semilla"], "limite_tiempo": A.LIMITE_TIEMPO, "iteraciones_max": f.get("n_iter"),
                "q": [q_min, q_max], "p": A.ALEATORIEDAD, "peso_inicial": A.PESO_INICIAL,
                "sigma": list(A.SIGMA), "reinicio_pesos": A.REINICIO_PESOS, "temperatura_inicial": t0,
                "temperatura_final": A.TEMPERATURA_FINAL * t0 if t0 else None,
                "destruccion": [nombre for nombre, _ in A.DESTRUCCION],
                "reparacion": [nombre for nombre, _ in A.REPARACION],
                "busqueda_local": [nombre for nombre, _ in A.BUSQUEDA_LOCAL],
                "motor": f["motor"], "origen": f"{excel.name}, réplica {f['replica']}",
            },
        },
        "instancia": inst,
        "solucion": {
            "ruta": ruta,
            "politica": {str(c): int(s) for c, s in zip(clientes, politica)},
            "estado": "HEURISTICA",
            "objetivo": f["costo"],
            "inicial": f.get("inicial"),
            "segundos": f["segundos"],
            "segundos_inicial": f["segundos_inicial"],
            "segundos_total": f["segundos"],
            "segundos_busqueda": f["segundos_busqueda"],
            "iteraciones": f["iteraciones"],
            "segundos_por_iteracion": f["segundos_por_iteracion"],
            "iteracion_mejor": f["iteracion_mejor"],
            "segundos_mejor": f["segundos_mejor"],
            "tiempo_agotado": f.get("tiempo_agotado") == "Sí",
            "evaluaciones": {"exactas": f["evaluaciones_exactas"], "heuristicas": f["evaluaciones_heuristicas"]},
        },
    }


def main():
    excel = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else EXCEL
    if not excel.is_file():
        sys.exit(f"No está {excel}")
    instancias, escritos, iguales = {}, 0, 0
    for (nombre, clave), f in sorted(mejores_replicas(excel).items()):
        archivo = DESTINO / clave / f"{nombre}.json"
        if archivo.exists():
            guardado = json.loads(archivo.read_text(encoding="utf-8"))["solucion"]["objetivo"]
            if f["costo"] >= guardado - A.EPS:
                iguales += 1
                continue
        if nombre not in instancias:
            instancias[nombre] = json.loads((INSTANCIAS / f"{nombre}.json").read_text(encoding="utf-8"))
        archivo.parent.mkdir(parents=True, exist_ok=True)
        temporal = archivo.with_suffix(".tmp")
        temporal.write_text(json.dumps(salida(f, instancias[nombre], excel), indent=2, ensure_ascii=False) + "\n",
                            encoding="utf-8")
        os.replace(temporal, archivo)
        escritos += 1
    print(f"{escritos} JSON escritos en {DESTINO} ({iguales} ya estaban con un costo igual o mejor)")


if __name__ == "__main__":
    main()
