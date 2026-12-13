"""Corridas por lote de las 6 metaheurísticas del TRPPD-H3 con un mismo criterio de parada:
10 minutos o 1000 iteraciones por réplica, lo que pase primero.

    python script_metaheuristicas.py all       # N = 5 a 200 (las 340 instancias)
    python script_metaheuristicas.py 80        # solo N = 80 (también 80,100 o 80-120)
    python script_metaheuristicas.py 200 --alg ils_exacto,alns_exacto --replicas 3-4 --id 1
    python script_metaheuristicas.py 10 --id 1 --replicas 1 --tiempo 5 --iter 50   # prueba corta

Metaheurísticas (con evaluación de los vecinos exacta, DP O(n²), o heurística, regla del umbral O(n)):

    ils_exacto, ils_heuristico     ILS de Erdoğan et al. (2012), Algoritmo 4.2
    its_exacto, its_heuristico     ITS de Erdoğan et al. (2012), Algoritmo 4.3
    alns_exacto, alns_heuristico   ALNS de Hornstra et al. (2020), Algoritmo 1

Parada de cada réplica, lo que pase primero:

  - LIMITE_TIEMPO = 600 s, contando la solución inicial (2 fases en ILS e ITS; inserción de los
    clientes al azar en ALNS). La solución inicial se termina aunque pase el plazo.
  - ITERACIONES_MAX = 1000 iteraciones del ciclo principal en toda la réplica:
      ILS   perturbación + búsqueda local. Como en Erdoğan, parte de las dos soluciones de 2 fases
            (sentido del TSP e inverso), así que hace 500 desde cada una.
      ITS   perturbación + búsqueda tabú de PASOS_TABU = 14 pasos (⌊√200⌋, el valor del lote de
            Erdoğan); 500 iteraciones desde cada solución inicial.
      ALNS  destruir + reparar (+ búsqueda local con cada nueva mejor solución y cada 100
            iteraciones). La temperatura baja según el tope que esté más cerca de cumplirse.
    En ILS e ITS el tiempo y las iteraciones que quedan se reparten entre las corridas que faltan:
    si la primera se corta antes, la segunda puede usar lo que sobró. Si solo un sentido es
    factible, ese hace las 1000.

El script es autónomo: solo necesita la carpeta Instancias/ (junto al script o una carpeta más
arriba) y openpyxl; con NumPy el DP exacto es más rápido y da los mismos números. Lleva una copia
exacta del núcleo de ALNS_exacto.py (bloque "NÚCLEO ALNS", cuya evaluación de rutas también usan
ILS e ITS) y de ILS e ITS de lote_heuristicas_trppdh3.py: con la misma semilla y los mismos topes da
las mismas rutas que lote_heuristicas_trppdh3.py y lote_alns_trppdh3.py. Cada réplica r usa la
semilla r.

Salida, en la carpeta de este script (el nombre lleva los topes, para no mezclar corridas):

  - metaheuristicas_600s_1000it.xlsx: Resumen por banco y N, una fila por instancia (BKS entre
    las 6 metaheurísticas, costo promedio y mejor, GAP, tiempos, iteraciones y réplicas cortadas
    por tiempo), una por réplica (mismas columnas que heuristicas_alns.xlsx) y las definiciones.
  - metaheuristicas_600s_1000it/<algoritmo>/<instancia>.json: la mejor réplica de cada algoritmo,
    en el formato trppdh3-salida/1 de la Página Web 1.

Este Excel NO va en Outputs/resumenes/heuristicas/: excel_resultados_trppdh3.py lee todos los Excel
de esa carpeta y mezclaría estas réplicas con las de N_iter = 200 o 1 hora.

Con REANUDAR = True las réplicas que ya están en el Excel no se repiten, así que basta volver a
ejecutar el script para seguir. Varios procesos pueden correr a la vez en la misma carpeta (por
ejemplo, uno por N o por algoritmo) y escriben el mismo Excel sin borrarse filas entre sí. El Excel
se reescribe como mucho cada GUARDAR_CADA segundos (con N chico una réplica dura milisegundos) y
siempre al terminar o al detenerse con Ctrl+C o SIGTERM (fin de tiempo de un trabajo SLURM).
"""

import json
import math
import os
import platform
import re
import signal
import sys
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

try:
    import numpy as np
except ImportError:   # sin NumPy se usa el DP en Python puro (mismos resultados, más lento)
    np = None

# ============================ Corridas ============================
REPLICAS = range(1, 11)   # réplicas por instancia y algoritmo; la réplica r usa la semilla r
LIMITE_TIEMPO = 600       # segundos por réplica (solución inicial + búsqueda)
ITERACIONES_MAX = 1000    # iteraciones del ciclo principal por réplica (ILS e ITS: entre los 2 sentidos)
PASOS_TABU = 14           # pasos de la búsqueda tabú en cada iteración de ITS (⌊√200⌋, como en Erdoğan)
REANUDAR = True           # no repite las réplicas que ya están en el Excel
GUARDAR_CADA = 60         # segundos mínimos entre dos escrituras del Excel
# ==================================================================

# N y sufijo del archivo en Instancias/ (las 340 instancias del proyecto)
TAMANOS = ([(n, "") for n in (5, 10, 15, 20, 25)]
           + [(n, "Erdogan") for n in (30, 40, 50, 60, 80, 100, 120, 140, 160, 180, 200)])
IDS = range(1, 11)

# Orden de las columnas del Excel (el del Excel general); en cada instancia se corren en este orden
ALGORITMOS = {
    "ils_exacto": {"nombre": "ILS exacto · Erdoğan et al. (2012)", "corto": "ILS exacto",
                   "familia": "erdogan", "metodo": "ils", "evaluacion": "exacta"},
    "ils_heuristico": {"nombre": "ILS heurístico · Erdoğan et al. (2012)", "corto": "ILS heurístico",
                       "familia": "erdogan", "metodo": "ils", "evaluacion": "heuristica"},
    "its_exacto": {"nombre": "ITS exacto · Erdoğan et al. (2012)", "corto": "ITS exacto",
                   "familia": "erdogan", "metodo": "its", "evaluacion": "exacta"},
    "its_heuristico": {"nombre": "ITS heurístico · Erdoğan et al. (2012)", "corto": "ITS heurístico",
                       "familia": "erdogan", "metodo": "its", "evaluacion": "heuristica"},
    "alns_exacto": {"nombre": "ALNS exacto · Hornstra et al. (2020)", "corto": "ALNS exacto",
                    "familia": "hornstra", "metodo": "alns", "evaluacion": "exacta"},
    "alns_heuristico": {"nombre": "ALNS heurístico · Hornstra et al. (2020)", "corto": "ALNS heurístico",
                        "familia": "hornstra", "metodo": "alns", "evaluacion": "heuristica"},
}

CARPETA_SCRIPT = Path(__file__).resolve().parent
# Instancias/ junto al script o una carpeta más arriba (estructura del repositorio)
CARPETA_INSTANCIAS = next((c / "Instancias" for c in (CARPETA_SCRIPT, CARPETA_SCRIPT.parent)
                           if (c / "Instancias").is_dir()), CARPETA_SCRIPT / "Instancias")
CARPETA_SALIDA = CARPETA_SCRIPT   # JSON y Excel, junto a este script
FORMATO = "trppdh3-salida/1"
MOTOR = f"Python {platform.python_version()}" + (f" + NumPy {np.__version__}" if np else "")


# El bloque "NÚCLEO ALNS" es una copia exacta del de ALNS_exacto.py y lote_alns_trppdh3.py. Además
# del ALNS, tiene la evaluación de rutas (Problema, evaluar_exacto, evaluar_heuristico) y el
# generador al azar (crear_azar) que usan ILS e ITS: es la de lote_heuristicas_trppdh3.py extendida
# a rutas parciales (m clientes en vez de n), y con rutas completas da los mismos números.

# ======================== NÚCLEO ALNS: inicio ========================
# Este bloque se copia sin cambios en lote_alns_trppdh3.py.

EPS = 1e-9
INF = math.inf
M32 = 0xFFFFFFFF
N_NUMPY = 25   # desde este largo de ruta el DP vectorizado es más rápido (dan lo mismo)

# Parámetros de Hornstra et al. (2020, Sección 6.1)
Q_MIN, Q_MAX = 0.10, 0.35        # fracción de los clientes que se quitan en cada iteración
ALEATORIEDAD = 3                 # p de los operadores de destrucción: y = ⌈U^p · N⌉
PESO_INICIAL = 100               # peso inicial de cada operador
SIGMA = (11, 3, 4)               # premio: nueva mejor solución, mejora la actual, aceptada sin mejorar
REINICIO_PESOS = 100             # iteraciones entre reinicios de los pesos (+ búsqueda local)
PEOR_INICIAL, PROB_INICIAL = 0.05, 0.5   # T0: una solución 5 % peor se acepta con prob. 0,5
TEMPERATURA_FINAL = 0.002        # al final la temperatura es el 0,2 % de T0


class Problema:
    """Datos de la instancia por nodo (índice 0 = depósito) y memoria de trabajo."""

    def __init__(self, instancia):
        n = int(instancia["n"])
        nodos = n + 1

        def vector(v):
            return [float(x) for x in v] if isinstance(v, list) else [float(v)] * nodos

        self.n = n
        self.c = [[float(x) for x in fila] for fila in instancia["c"]]
        self.alpha = vector(instancia["alpha"])
        self.beta = vector(instancia["beta"])
        self.alpha[0] = 0.0
        self.beta[0] = 0.0
        self.ua, self.la, self.ub, self.lb = (vector(instancia[p]) for p in ("ua", "la", "ub", "lb"))
        self.ha = [u + l for u, l in zip(self.ua, self.la)]
        self.hb = [u + l for u, l in zip(self.ub, self.lb)]
        q = instancia.get("Q")
        self.Q = float(q) if q is not None else max(sum(self.alpha), sum(self.beta))
        # Memoria de trabajo de las evaluaciones, para no reservarla en cada ruta
        self.f = [0.0] * nodos
        self.sig = [0] * nodos
        self.suf_a = [0.0] * nodos
        self.suf_b = [0.0] * nodos
        self.suf_ha = [0.0] * nodos
        self.suf_hb = [0.0] * nodos
        self.numpy = np is not None
        if self.numpy:
            self.np_alpha, self.np_beta = np.array(self.alpha), np.array(self.beta)
            self.np_ub, self.np_lb, self.np_ha = np.array(self.ub), np.array(self.lb), np.array(self.ha)
            self._pesos, self._triu = {}, {}

    def pesos(self, m):
        """Peso de cada posición de una ruta de m clientes: m − k (k = 0..m−1)."""
        if m not in self._pesos:
            self._pesos[m] = np.arange(m, 0, -1, dtype=float)
            self._triu[m] = np.triu(np.ones((m, m), dtype=bool))
        return self._pesos[m], self._triu[m]


def carga_maxima(P, ruta):
    """Mayor carga a bordo (y + w + z) a lo largo de la ruta; no depende de las políticas."""
    alpha, beta = P.alpha, P.beta
    carga = 0.0
    for i in ruta:
        carga += alpha[i]
    maxima = carga
    for i in ruta:
        carga += beta[i] - alpha[i]
        if carga > maxima:
            maxima = carga
    return maxima


def factible(P, ruta):
    """La carga a bordo nunca supera Q; sale del depósito con las entregas de los clientes de la ruta."""
    alpha, beta, tope = P.alpha, P.beta, P.Q + EPS
    carga = 0.0
    for i in ruta:
        carga += alpha[i]
    if carga > tope:
        return False
    for i in ruta:
        carga += beta[i] - alpha[i]
        if carga > tope:
            return False
    return True


def parte_fija(P, ruta):
    """Viaje y operaciones obligatorias con sus pesos; INF si la ruta supera Q."""
    if not factible(P, ruta):
        return INF
    m, c, alpha, beta, ua, lb = len(ruta), P.c, P.alpha, P.beta, P.ua, P.lb
    fijo = 0.0
    previo = 0
    for k in range(m):
        i = ruta[k]
        fijo += (m - k) * (c[previo][i] + ua[i] * alpha[i]) + (m - k - 1) * lb[i] * beta[i]
        previo = i
    return fijo


def viaje_ponderado(P, ruta):
    """Parte de Σ D_i que es viaje: cada c_ij por los clientes que todavía esperan."""
    m, c = len(ruta), P.c
    total = 0.0
    previo = 0
    for k in range(m):
        total += (m - k) * c[previo][ruta[k]]
        previo = ruta[k]
    return total


def politica_de(ruta, con_p2):
    """Política de cada cliente {cliente: s}: s = 0 es la Política 2 y s = 1 la Política 1."""
    return {int(i): (0 if con_p2[k] else 1) for k, i in enumerate(ruta)}


def _dp_python(P, ruta):
    """DP de evaluar_exacto en Python puro: llena P.f y P.sig y devuelve f(0)."""
    m, alpha, beta, ub, lb, ha = len(ruta), P.alpha, P.beta, P.ub, P.lb, P.ha
    f, sig, suf_a = P.f, P.sig, P.suf_a
    suf_a[m] = 0.0
    for k in range(m - 1, -1, -1):
        suf_a[k] = suf_a[k + 1] + alpha[ruta[k]]
    f[m] = 0.0
    for i in range(m - 1, -1, -1):
        z = 0.0
        theta = 0.0
        mejor = INF
        arg = m
        for j in range(i + 1, m + 1):
            cl = ruta[j - 1]
            W = m - j + 1
            base = (ub[cl] * W + lb[cl] * (W - 1)) * z
            # Sin recogidas que mover, la Política 2 equivale a la 1 (Erdoğan: p_ij = θ)
            p = theta + base + (ha[cl] * suf_a[j] * (W - 1) if z + beta[cl] > 0 else 0)
            if p + f[j] < mejor:
                mejor = p + f[j]
                arg = j
            theta += base
            z += beta[cl]
        f[i] = mejor
        sig[i] = arg
    return f[0]


def _dp_numpy(P, ruta):
    """El mismo DP con la matriz p_ij armada de una vez; sumas en el mismo orden, mismos números."""
    m = len(ruta)
    r = np.fromiter(ruta, dtype=np.intp, count=m)
    W, triu = P.pesos(m)
    beta = P.np_beta[r]
    A = P.np_ub[r] * W + P.np_lb[r] * (W - 1)
    suf_a = np.zeros(m + 1)
    suf_a[:m] = np.cumsum(P.np_alpha[r][::-1])[::-1]
    H = P.np_ha[r] * suf_a[1:] * (W - 1)
    bc = np.zeros(m + 1)
    bc[1:] = np.cumsum(beta)
    Z = bc[None, :m] - bc[:m, None]
    base = np.where(triu, A[None, :] * Z, 0.0)
    theta = np.zeros((m, m))
    theta[:, 1:] = np.cumsum(base, axis=1)[:, :-1]
    p = theta + base + np.where(Z + beta[None, :] > 0, H[None, :], 0.0)
    f = np.zeros(m + 1)
    sig = P.sig
    for i in range(m - 1, -1, -1):
        v = p[i, i:] + f[i + 1:]
        k = int(v.argmin())
        f[i] = v[k]
        sig[i] = i + 1 + k
    return float(f[0])


def evaluar_exacto(P, ruta, con_politica=False, cota=INF):
    """Algoritmo 2.1 + DP de Erdoğan et al. adaptados a Σ D_i, en O(m²), para una ruta de m
    clientes (completa o parcial). Devuelve Σ D_i, o (Σ D_i, política) con con_politica.
    Poda: si la parte fija ya alcanza la cota, el DP no puede bajarla y se devuelve INF."""
    fijo = parte_fija(P, ruta)
    if fijo == INF or fijo >= cota:
        return (INF, None) if con_politica else INF
    m = len(ruta)
    costo = fijo + (_dp_numpy(P, ruta) if P.numpy and m >= N_NUMPY else _dp_python(P, ruta))
    if not con_politica:
        return costo
    beta, sig = P.beta, P.sig
    con_p2 = [False] * m
    i = 0
    while i < m:
        j = sig[i]
        z = 0.0
        for k in range(i, j - 1):
            z += beta[ruta[k]]
        if j < m and z + beta[ruta[j - 1]] > 0:
            con_p2[j - 1] = True
        i = j
    return costo, politica_de(ruta, con_p2)


def primer_tramo(N, gamma):
    """k*_1 del caso especial de la Sección 2.2 de Erdoğan et al., fórmulas (13) y (14)."""
    if N < 2:
        return INF
    if gamma < 1e-12:
        return 1
    r = 1 / gamma
    p = math.floor((1 - 2 * r + math.sqrt((2 * r - 1) ** 2 + 8 * N * r)) / 2)
    if p < 2:
        return INF
    return max(1, (gamma * (p - 1)) / 2 + N / p)


def evaluar_heuristico(P, ruta, con_politica=False, cota=INF):
    """Evaluación heurística en O(m) (umbral de recogidas a bordo de Erdoğan et al.), con los
    pesos de latencia; la misma poda que evaluar_exacto."""
    fijo = parte_fija(P, ruta)
    if fijo == INF or fijo >= cota:
        return (INF, None) if con_politica else INF
    m, alpha, beta, ub, lb, ha, hb = len(ruta), P.alpha, P.beta, P.ub, P.lb, P.ha, P.hb
    suf_a, suf_b, suf_ha, suf_hb = P.suf_a, P.suf_b, P.suf_ha, P.suf_hb
    suf_a[m] = suf_b[m] = suf_ha[m] = suf_hb[m] = 0.0
    for k in range(m - 1, -1, -1):
        i = ruta[k]
        suf_a[k] = suf_a[k + 1] + alpha[i]
        suf_b[k] = suf_b[k + 1] + beta[i]
        suf_ha[k] = suf_ha[k + 1] + ha[i]
        suf_hb[k] = suf_hb[k + 1] + hb[i]

    def umbral(i):
        N = m - i
        if suf_b[i] <= 0 or suf_hb[i] <= 0:
            return INF
        return primer_tramo(N, (suf_ha[i] * suf_a[i]) / (suf_hb[i] * suf_b[i])) * (suf_b[i] / N)

    con_p2 = [False] * m if con_politica else None
    costo = 0.0
    z = 0.0
    tope = umbral(0)
    for j in range(1, m + 1):
        cl = ruta[j - 1]
        W = m - j + 1
        costo += (ub[cl] * W + lb[cl] * (W - 1)) * z
        if j < m and z + beta[cl] > 0 and z + beta[cl] >= tope - EPS:
            costo += ha[cl] * suf_a[j] * (W - 1)
            if con_politica:
                con_p2[j - 1] = True
            z = 0.0
            tope = umbral(j)
        else:
            z += beta[cl]
    if con_politica:
        return fijo + costo, politica_de(ruta, con_p2)
    return fijo + costo


def _imul(a, b):
    return (a * b) & M32


def crear_azar(semilla):
    """Generador en [0, 1) con semilla (mulberry32), el mismo del resto del proyecto."""
    estado = semilla & M32

    def azar():
        nonlocal estado
        estado = (estado + 0x6D2B79F5) & M32
        t = _imul(estado ^ (estado >> 15), 1 | estado)
        t = ((t + _imul(t ^ (t >> 7), 61 | t)) & M32) ^ t
        return ((t ^ (t >> 14)) & M32) / 4294967296

    return azar


class TiempoAgotado(Exception):
    """Se acabó el tiempo de la réplica."""


class Contexto:
    """Una corrida: evaluación de los operadores (exacta o heurística), azar, plazo y conteos."""

    def __init__(self, P, evaluacion, azar, plazo=None):
        self.P = P
        self.n = P.n
        self.evaluacion = evaluacion
        self.azar = azar
        self.plazo = plazo   # time.perf_counter() en que se acaba el tiempo
        self.agotado = False
        self.cuenta = {"exactas": 0, "heuristicas": 0}

    def exacto(self, ruta, cota=INF):
        self.cuenta["exactas"] += 1
        return evaluar_exacto(self.P, ruta, cota=cota)

    def politica(self, ruta, cota=INF):
        """Evaluación de los operadores: el DP (exacta) o la regla del umbral (heurística)."""
        if self.evaluacion == "exacta":
            return self.exacto(ruta, cota)
        self.cuenta["heuristicas"] += 1
        return evaluar_heuristico(self.P, ruta, cota=cota)

    def revisar(self):
        if self.plazo is not None and time.perf_counter() > self.plazo:
            self.agotado = True
            raise TiempoAgotado

    def entero(self, k):
        """Entero al azar en 0..k−1."""
        return math.floor(self.azar() * k)

    def y_esimo(self, cantidad):
        """Índice (0..cantidad−1) del y-ésimo elemento, y = ⌈U^p · cantidad⌉ (Algoritmo 2)."""
        return min(cantidad, max(1, math.ceil(self.azar() ** ALEATORIEDAD * cantidad))) - 1

    def ruleta(self, pesos):
        """Índice elegido con probabilidad proporcional a su peso."""
        r = self.azar() * sum(pesos)
        acumulado = 0.0
        for i, w in enumerate(pesos):
            acumulado += w
            if r < acumulado:
                return i
        return len(pesos) - 1


# --------------------------- Destrucción ---------------------------

def destruir_aleatorio(B, ruta, q):
    """Random removal: q clientes al azar."""
    resto, bolsa = list(ruta), []
    for _ in range(min(q, len(resto))):
        bolsa.append(resto.pop(B.entero(len(resto))))
    return resto, bolsa


def _destruir_peores(B, ruta, q, costo):
    """Algoritmo 2: quita, una a una, el y-ésimo cliente de mayor costo c_i = f(s) − f(s_−i).
    Quitar un cliente solo baja la carga, así que las rutas que quedan son factibles."""
    resto, bolsa = list(ruta), []
    while len(bolsa) < q and resto:
        B.revisar()
        actual = costo(resto)
        aportes = sorted(((actual - costo(resto[:k] + resto[k + 1:]), k) for k in range(len(resto))),
                         key=lambda x: (-x[0], x[1]))
        bolsa.append(resto.pop(aportes[B.y_esimo(len(aportes))][1]))
    return resto, bolsa


def destruir_peor(B, ruta, q):
    """Worst removal: c_i con Σ D_i completo."""
    return _destruir_peores(B, ruta, q, B.politica)


def destruir_peor_distancia(B, ruta, q):
    """Worst distance removal: c_i solo con el viaje ponderado."""
    return _destruir_peores(B, ruta, q, lambda r: viaje_ponderado(B.P, r))


def destruir_peor_manipulacion(B, ruta, q):
    """Worst handling removal: c_i solo con la manipulación (Σ D_i menos el viaje ponderado)."""
    return _destruir_peores(B, ruta, q, lambda r: B.politica(r) - viaje_ponderado(B.P, r))


def destruir_relacionado(B, ruta, q):
    """Related removal: un cliente al azar y luego, para un cliente al azar de la bolsa, el
    y-ésimo más relacionado de la ruta, con R(i, j) = 1 / c_ij."""
    c = B.P.c
    resto, bolsa = list(ruta), []
    if not resto:
        return resto, bolsa
    bolsa.append(resto.pop(B.entero(len(resto))))
    while len(bolsa) < q and resto:
        u = bolsa[B.entero(len(bolsa))]
        cercanos = sorted(range(len(resto)), key=lambda k: (c[u][resto[k]], k))   # mayor R primero
        bolsa.append(resto.pop(cercanos[B.y_esimo(len(cercanos))]))
    return resto, bolsa


def destruir_menor_cantidad(B, ruta, q):
    """Minimum quantity removal: el y-ésimo cliente de menor demanda α + β, hasta q."""
    alpha, beta = B.P.alpha, B.P.beta
    resto, bolsa = list(ruta), []
    while len(bolsa) < q and resto:
        orden = sorted(range(len(resto)), key=lambda k: (alpha[resto[k]] + beta[resto[k]], k))
        bolsa.append(resto.pop(orden[B.y_esimo(len(orden))]))
    return resto, bolsa


DESTRUCCION = [("aleatoria", destruir_aleatorio), ("peor", destruir_peor),
               ("peor_distancia", destruir_peor_distancia), ("peor_manipulacion", destruir_peor_manipulacion),
               ("relacionada", destruir_relacionado), ("menor_cantidad", destruir_menor_cantidad)]


# --------------------------- Reparación ---------------------------

def _posicion_menos_cargada(P, ruta, cliente):
    """Si ninguna posición es factible: la que deja la menor carga máxima."""
    return min(range(len(ruta) + 1), key=lambda p: (carga_maxima(P, ruta[:p] + [cliente] + ruta[p:]), p))


def mejor_posicion(B, ruta, cliente):
    """Posición factible de menor costo (la primera si empatan) o None si no hay."""
    mejor_pos, mejor_valor = None, INF
    for p in range(len(ruta) + 1):
        B.revisar()
        valor = B.politica(ruta[:p] + [cliente] + ruta[p:], mejor_valor)
        if valor < mejor_valor:
            mejor_pos, mejor_valor = p, valor
    return mejor_pos


def _insertar(B, ruta, cliente, p):
    if p is None:
        p = _posicion_menos_cargada(B.P, ruta, cliente)
    ruta.insert(p, cliente)


def reparar_aleatorio(B, ruta, bolsa):
    """Random repair: un cliente al azar de la bolsa en una posición factible al azar."""
    ruta, bolsa = list(ruta), list(bolsa)
    while bolsa:
        B.revisar()
        cliente = bolsa.pop(B.entero(len(bolsa)))
        factibles = [p for p in range(len(ruta) + 1) if factible(B.P, ruta[:p] + [cliente] + ruta[p:])]
        _insertar(B, ruta, cliente, factibles[B.entero(len(factibles))] if factibles else None)
    return ruta


def reparar_mejor(B, ruta, bolsa):
    """Sequential best insertion: un cliente al azar de la bolsa en su mejor posición factible."""
    ruta, bolsa = list(ruta), list(bolsa)
    while bolsa:
        cliente = bolsa.pop(B.entero(len(bolsa)))
        _insertar(B, ruta, cliente, mejor_posicion(B, ruta, cliente))
    return ruta


def reparar_perturbado(B, ruta, bolsa):
    """Perturbed sequential best insertion: un cliente al azar en su y-ésima mejor posición
    factible, y entero al azar entre 0 y min(3, posiciones factibles − 1)."""
    ruta, bolsa = list(ruta), list(bolsa)
    while bolsa:
        cliente = bolsa.pop(B.entero(len(bolsa)))
        opciones = []
        for p in range(len(ruta) + 1):
            B.revisar()
            valor = B.politica(ruta[:p] + [cliente] + ruta[p:])
            if valor < INF:
                opciones.append((valor, p))
        opciones.sort()
        _insertar(B, ruta, cliente, opciones[B.entero(min(4, len(opciones)))][1] if opciones else None)
    return ruta


REPARACION = [("aleatoria", reparar_aleatorio), ("mejor_insercion", reparar_mejor),
              ("mejor_insercion_perturbada", reparar_perturbado)]


# --------------------------- Búsqueda local ---------------------------

def _reinsercion(ruta):
    m = len(ruta)
    for i in range(m):
        resto = ruta[:i] + ruta[i + 1:]
        for p in range(m):
            if p != i:
                yield resto[:p] + [ruta[i]] + resto[p:]


def _intercambio(ruta):
    m = len(ruta)
    for i in range(m - 1):
        for j in range(i + 1, m):
            r = list(ruta)
            r[i], r[j] = r[j], r[i]
            yield r


def _dos_opt(ruta):
    m = len(ruta)
    for i in range(m - 1):
        for j in range(i + 1, m):
            yield ruta[:i] + ruta[i:j + 1][::-1] + ruta[j + 1:]


def _or_opt(ruta):
    """Bloque de 2 o 3 clientes seguidos a otra posición de la ruta (adaptación de inter 3-opt)."""
    m = len(ruta)
    for largo in (2, 3):
        for i in range(m - largo + 1):
            bloque, resto = ruta[i:i + largo], ruta[:i] + ruta[i + largo:]
            for p in range(len(resto) + 1):
                if p != i:
                    yield resto[:p] + bloque + resto[p:]


BUSQUEDA_LOCAL = [("reinsercion", _reinsercion), ("intercambio", _intercambio), ("2-opt", _dos_opt),
                  ("or-opt", _or_opt)]


def busqueda_local(B, ruta, costo):
    """Algoritmo 3: aplica el mejor movimiento del operador k mientras mejore; al mejorar vuelve
    al primero (reinserción). El mejor vecino se elige con la evaluación del algoritmo y se
    acepta si su Σ D_i exacto mejora. Si se acaba el tiempo, devuelve la ruta a la que llegó."""
    k = 0
    try:
        while k < len(BUSQUEDA_LOCAL):
            mejor, valor_mejor = None, INF
            for i, vecino in enumerate(BUSQUEDA_LOCAL[k][1](ruta)):
                if i % 64 == 0:
                    B.revisar()
                valor = B.politica(vecino, valor_mejor - EPS)
                if valor < valor_mejor - EPS:
                    mejor, valor_mejor = vecino, valor
            if mejor is not None:
                exacto = valor_mejor if B.evaluacion == "exacta" else B.exacto(mejor)
                if exacto < costo - EPS:
                    ruta, costo = mejor, exacto
                    k = 0
                    continue
            k += 1
    except TiempoAgotado:
        pass
    return ruta, costo


# ------------------------------- ALNS -------------------------------

def solucion_inicial(B):
    """Sección 4.1: los clientes en orden al azar, cada uno en su mejor posición factible."""
    orden = list(range(1, B.n + 1))
    for k in range(len(orden) - 1, 0, -1):   # Fisher-Yates con el generador de la corrida
        j = B.entero(k + 1)
        orden[k], orden[j] = orden[j], orden[k]
    ruta = []
    for cliente in orden:
        _insertar(B, ruta, cliente, mejor_posicion(B, ruta, cliente))
    return ruta


def alns(instancia, evaluacion, semilla, limite_tiempo=None, iteraciones_max=None, aviso=None):
    """Algoritmo 1 de Hornstra et al. sobre una instancia; devuelve la mejor ruta y sus datos.

    Para al cumplir limite_tiempo (segundos, contando la solución inicial) o iteraciones_max.
    aviso(iteracion, segundos, mejor_costo), si se da, se llama cada vez que mejora la mejor."""
    inicio = time.perf_counter()
    P = Problema(instancia)
    B = Contexto(P, evaluacion, crear_azar(semilla))
    n = P.n
    q_min = max(1, math.floor(Q_MIN * n + 0.5))
    q_max = max(q_min, math.floor(Q_MAX * n + 0.5))

    # La solución inicial se termina aunque pase el plazo (una ruta completa es lo mínimo)
    for _ in range(100):
        ruta = solucion_inicial(B)
        costo = B.exacto(ruta)
        if costo < INF:
            break
    else:
        raise ValueError("No se encontró una solución inicial que respete la capacidad Q")
    fin_inicial = time.perf_counter()
    segundos_inicial = fin_inicial - inicio
    if limite_tiempo is not None:
        B.plazo = inicio + limite_tiempo
    inicial = costo
    mejor_ruta, mejor_costo = ruta, costo
    T0 = PEOR_INICIAL * costo / math.log(1 / PROB_INICIAL)
    pesos_d, pesos_r = [PESO_INICIAL] * len(DESTRUCCION), [PESO_INICIAL] * len(REPARACION)
    usos_d, usos_r = [0] * len(DESTRUCCION), [0] * len(REPARACION)
    mejoras = []   # (iteración, segundos desde el inicio, Σ D_i) cada vez que mejora la mejor
    iteraciones = 0
    try:
        while iteraciones_max is None or iteraciones < iteraciones_max:
            ahora = time.perf_counter()
            if B.plazo is not None and ahora >= B.plazo:
                B.agotado = True
                break
            # Temperatura: de T0 a TEMPERATURA_FINAL·T0, geométrica en las iteraciones o en el tiempo;
            # con los dos topes, según el que esté más cerca de cumplirse (el que va a detenerlo)
            avance = 0.0
            if iteraciones_max is not None:
                avance = iteraciones / max(1, iteraciones_max - 1)
            if B.plazo is not None:
                avance = max(avance, (ahora - fin_inicial) / max(1e-9, B.plazo - fin_inicial))
            T = T0 * TEMPERATURA_FINAL ** min(1.0, avance)

            d, r = B.ruleta(pesos_d), B.ruleta(pesos_r)
            q = min(n, q_min + B.entero(q_max - q_min + 1))
            resto, bolsa = DESTRUCCION[d][1](B, ruta, q)
            nueva = REPARACION[r][1](B, resto, bolsa)
            nuevo = B.exacto(nueva)
            usos_d[d] += 1
            usos_r[r] += 1
            iteraciones += 1

            premio = 0
            if nuevo < mejor_costo - EPS:
                nueva, nuevo = busqueda_local(B, nueva, nuevo)
                mejor_ruta, mejor_costo = nueva, nuevo
                mejoras.append((iteraciones, time.perf_counter() - inicio, mejor_costo))
                premio = SIGMA[0]
                if aviso:
                    aviso(iteraciones, time.perf_counter() - inicio, mejor_costo)
            # Recocido simulado: mejor que la actual, siempre; peor, con prob. exp(−Δ/T)
            if nuevo < costo - EPS:
                premio = premio or SIGMA[1]
                ruta, costo = nueva, nuevo
            elif nuevo < INF and B.azar() < math.exp(-(nuevo - costo) / T):
                premio = premio or SIGMA[2]
                ruta, costo = nueva, nuevo
            pesos_d[d] += premio
            pesos_r[r] += premio

            if iteraciones % REINICIO_PESOS == 0:
                pesos_d, pesos_r = [PESO_INICIAL] * len(DESTRUCCION), [PESO_INICIAL] * len(REPARACION)
                ruta, costo = busqueda_local(B, ruta, costo)
                if costo < mejor_costo - EPS:
                    mejor_ruta, mejor_costo = ruta, costo
                    mejoras.append((iteraciones, time.perf_counter() - inicio, mejor_costo))
                    if aviso:
                        aviso(iteraciones, time.perf_counter() - inicio, mejor_costo)
    except TiempoAgotado:
        pass   # la iteración a medias se descarta; queda la mejor solución encontrada

    costo_final, politica = evaluar_exacto(P, mejor_ruta, True)
    segundos = time.perf_counter() - inicio
    busqueda = segundos - segundos_inicial
    ultima = mejoras[-1] if mejoras else (0, segundos_inicial, inicial)
    return {
        "ruta": [0, *map(int, mejor_ruta), 0],
        "politica": politica,
        "objetivo": costo_final,
        "inicial": inicial,
        "segundos": segundos,
        "segundos_inicial": segundos_inicial,
        "segundos_busqueda": busqueda,
        "iteraciones": iteraciones,
        "segundos_por_iteracion": busqueda / iteraciones if iteraciones else None,
        "iteracion_mejor": ultima[0],
        "segundos_mejor": ultima[1],
        "tiempo_agotado": B.agotado,
        "mejoras": mejoras,
        "evaluaciones": dict(B.cuenta),
        "operadores": {"destruccion": {nombre: u for (nombre, _), u in zip(DESTRUCCION, usos_d)},
                       "reparacion": {nombre: u for (nombre, _), u in zip(REPARACION, usos_r)}},
        "parametros": {
            "evaluacion": evaluacion, "metodo": "alns", "semilla": semilla,
            "limite_tiempo": limite_tiempo, "iteraciones_max": iteraciones_max,
            "q": [q_min, q_max], "p": ALEATORIEDAD, "peso_inicial": PESO_INICIAL, "sigma": list(SIGMA),
            "reinicio_pesos": REINICIO_PESOS, "temperatura_inicial": T0,
            "temperatura_final": TEMPERATURA_FINAL * T0,
            "destruccion": [nombre for nombre, _ in DESTRUCCION],
            "reparacion": [nombre for nombre, _ in REPARACION],
            "busqueda_local": [nombre for nombre, _ in BUSQUEDA_LOCAL],
        },
    }

# ========================= NÚCLEO ALNS: fin =========================


# ------------------------------ ILS e ITS · Erdoğan et al. (2012)
# Copia de lote_heuristicas_trppdh3.py (busqueda_local se llama aquí busqueda_local_ils,
# porque el núcleo ALNS tiene la suya)

def relocate(ruta, i, p, destino):
    """Relocate: el cliente de la posición i pasa a la posición p."""
    x = ruta[i]
    k = 0
    for m in range(len(ruta)):
        if m == i:
            continue
        if k == p:
            destino[k] = x
            k += 1
        destino[k] = ruta[m]
        k += 1
    if k == p:
        destino[k] = x
    return destino


def dos_opt(ruta, i, j, destino):
    """2-opt: invierte las posiciones i..j (i < j); quita los arcos que entran a i y salen de j."""
    for m in range(len(ruta)):
        destino[m] = ruta[m] if m < i or m > j else ruta[i + j - m]
    return destino


class Busqueda:
    """Contexto de una corrida: la evaluación de los vecinos (exacta o heurística) y el conteo
    de evaluaciones. Con la heurística, el mejor vecino se vuelve a evaluar con el DP exacto
    (Sección 4 de Erdoğan, tercer aspecto común), así que los costos que se comparan son
    siempre exactos."""

    def __init__(self, P, evaluacion, azar):
        self.P = P
        self.n = P.n
        self.evaluacion = evaluacion
        self.azar = azar
        self.cuenta = {"exactas": 0, "heuristicas": 0}
        self.buffer = [0] * P.n
        self.vecino = self.exacto if evaluacion == "exacta" else self._heuristico
        self.plazo = None       # time.perf_counter() en que se acaba el tiempo de esta corrida
        self.agotado = False

    def revisar(self):
        """Corta la búsqueda (TiempoAgotado) si se pasó el plazo."""
        if self.plazo is not None and time.perf_counter() > self.plazo:
            self.agotado = True
            raise TiempoAgotado

    # Las evaluaciones se cuentan aunque la poda evite el DP: son los vecinos revisados
    def exacto(self, ruta, cota=INF):
        self.cuenta["exactas"] += 1
        return evaluar_exacto(self.P, ruta, cota=cota)

    def _heuristico(self, ruta, cota=INF):
        self.cuenta["heuristicas"] += 1
        return evaluar_heuristico(self.P, ruta, cota=cota)


def explorar(B, ruta, visitar, cota):
    """Recorre relocate (n(n − 1) vecinos) y 2-opt (n(n − 1)/2). visitar(tipo, i, j, valor, ruta)
    recibe cada vecino factible que pueda ser elegido; la ruta es un buffer que se reutiliza.
    cota() es el valor que un vecino tiene que superar para ser elegido (poda)."""
    n, buffer, vecino = B.n, B.buffer, B.vecino
    for i in range(n):
        B.revisar()
        for p in range(n):
            if p == i:
                continue
            valor = vecino(relocate(ruta, i, p, buffer), cota())
            if valor < INF:
                visitar("relocate", i, p, valor, buffer)
    for i in range(n - 1):
        B.revisar()
        for j in range(i + 1, n):
            valor = vecino(dos_opt(ruta, i, j, buffer), cota())
            if valor < INF:
                visitar("2opt", i, j, valor, buffer)


def busqueda_local_ils(B, ruta, costo):
    """Búsqueda local con mejor mejora en relocate ∪ 2-opt ("Perform Best Move" del
    Algoritmo 4.2). Repite hasta que ningún vecino mejora. Devuelve (ruta, costo); si se acaba
    el tiempo, la ruta a la que había llegado."""
    while True:
        mejor = None
        valor_mejor = INF

        def visitar(_tipo, _i, _j, valor, r):
            nonlocal mejor, valor_mejor
            if valor < valor_mejor - EPS:
                valor_mejor = valor
                mejor = list(r)

        # Un vecino se elige solo si baja de valor_mejor − EPS
        try:
            explorar(B, ruta, visitar, lambda: valor_mejor - EPS)
        except TiempoAgotado:
            return ruta, costo
        if mejor is None:
            return ruta, costo
        exacto = valor_mejor if B.evaluacion == "exacta" else B.exacto(mejor)
        if exacto >= costo - EPS:
            return ruta, costo
        ruta, costo = mejor, exacto


def tabu(B, ruta, costo, iteraciones):
    """Algoritmo 4.1 (TS). En cada iteración se aplica el mejor relocate o 2-opt no tabú, aunque
    empeore; un movimiento tabú se acepta si mejora la mejor solución (aspiración). La lista tabú
    guarda el cliente reubicado (relocate) o el par de posiciones (2-opt) durante ⌊0,5·n⌋
    iteraciones. Devuelve la mejor (ruta, costo) visitada."""
    tenencia = max(1, math.floor(0.5 * B.n))
    lista = []
    es_tabu = set()
    actual = ruta
    mejor_ruta, mejor_costo = ruta, costo
    for _ in range(iteraciones):
        elegido = None
        valor_elegido = INF

        def visitar(tipo, i, j, valor, r):
            nonlocal elegido, valor_elegido
            clave = ("r", actual[i]) if tipo == "relocate" else ("o", i, j)
            if clave in es_tabu and not (valor < mejor_costo - EPS):
                return
            if valor < valor_elegido - EPS:
                valor_elegido = valor
                elegido = (clave, list(r))

        # Tabú o no, un vecino se elige solo si baja de valor_elegido − EPS
        try:
            explorar(B, actual, visitar, lambda: valor_elegido - EPS)
        except TiempoAgotado:
            break
        if elegido is None:
            break
        clave, actual = elegido
        costo_actual = valor_elegido if B.evaluacion == "exacta" else B.exacto(actual)
        lista.append(clave)
        es_tabu.add(clave)
        if len(lista) > tenencia:
            es_tabu.discard(lista.pop(0))
        if costo_actual < mejor_costo - EPS:
            mejor_ruta, mejor_costo = actual, costo_actual
    return mejor_ruta, mejor_costo


def perturbar(B, ruta, veces):
    """N_rand movimientos al azar (Algoritmo 4.2): relocate si i = j, 2-opt si no. Solo
    factibles: hasta 100 intentos por movimiento."""
    n, azar, P = B.n, B.azar, B.P

    def entero(k):
        return math.floor(azar() * k)

    actual = ruta
    for _ in range(veces):
        for _intento in range(100):
            i = entero(n)
            j = entero(n)
            if i == j:
                p = entero(n - 1)
                if p >= i:
                    p += 1
                candidata = relocate(actual, i, p, [0] * n)
            else:
                candidata = dos_opt(actual, min(i, j), max(i, j), [0] * n)
            if factible(P, candidata):
                actual = candidata
                break
    return actual


# ------------------------------ Heurística de 2 fases (soluciones iniciales de ILS e ITS)

def costo_ciclo(c, t):
    costo = 0
    m = len(t)
    for k in range(m):
        costo += c[t[k]][t[(k + 1) % m]]
    return costo


def vecino_mas_cercano(c, inicio):
    m = len(c)
    visitado = [False] * m
    tour = [inicio]
    visitado[inicio] = True
    while len(tour) < m:
        u = tour[-1]
        mejor = -1
        for v in range(m):
            if not visitado[v] and (mejor < 0 or c[u][v] < c[u][mejor]):
                mejor = v
        tour.append(mejor)
        visitado[mejor] = True
    return tour


def mejorar_tsp(c, tour):
    """2-opt y Or-opt (tramos de 1 a 3 nodos, en ambos sentidos) con primera mejora."""
    m = len(tour)
    t = list(tour)
    mejora = True
    while mejora:
        mejora = False
        # 2-opt: invertir t[i..j]. En c asimétrica se suma el cambio de sentido de los arcos internos.
        for i in range(1, m - 1):
            invertidos = 0
            for j in range(i + 1, m):
                invertidos += c[t[j]][t[j - 1]] - c[t[j - 1]][t[j]]
                a = t[i - 1]
                b = t[(j + 1) % m]
                delta = c[a][t[j]] + c[t[i]][b] - c[a][t[i]] - c[t[j]][b] + invertidos
                if delta < -EPS:
                    t = t[:i] + t[i:j + 1][::-1] + t[j + 1:]
                    mejora = True
                    break
            if mejora:
                break
        if mejora:
            continue
        # Or-opt: mover t[i..i+L−1] entre t[p] y t[p+1], con o sin invertirlo
        for L in range(1, 4):
            i = 1
            while i + L - 1 < m and not mejora:
                tramo = t[i:i + L]
                resto = t[:i] + t[i + L:]
                base = costo_ciclo(c, resto)
                actual = costo_ciclo(c, t)
                for p in range(len(resto)):
                    if p == i - 1:
                        continue
                    sig = resto[(p + 1) % len(resto)]
                    for orden in (tramo, tramo[::-1]):
                        interno = 0
                        for k in range(L - 1):
                            interno += c[orden[k]][orden[k + 1]]
                        nuevo = base - c[resto[p]][sig] + c[resto[p]][orden[0]] + interno + c[orden[L - 1]][sig]
                        if nuevo < actual - EPS:
                            t = resto[:p + 1] + list(orden) + resto[p + 1:]
                            mejora = True
                            break
                    if mejora:
                        break
                i += 1
            if mejora:
                break
    return t


def tsp(c):
    """Ciclo TSP por todos los nodos (depósito incluido), rotado para empezar en 0."""
    mejor = None
    costo = INF
    for inicio in range(len(c)):
        t = mejorar_tsp(c, vecino_mas_cercano(c, inicio))
        k = costo_ciclo(c, t)
        if k < costo - EPS:
            costo = k
            cero = t.index(0)
            mejor = t[cero:] + t[:cero]
    return {"tour": mejor, "costo": costo}


def dos_fases(P):
    """Fase 1: ciclo TSP. Fase 2 (Mosheiov): para cada sentido del ciclo (el del TSP y el
    inverso) se evalúan las n rotaciones factibles con el Algoritmo 2.1 adaptado y se guarda la
    mejor. Las dos son las soluciones iniciales de ILS e ITS."""
    ciclo = tsp(P.c)
    circulo = ciclo["tour"][1:]
    direcciones = []
    for d, sec in enumerate((circulo, circulo[::-1])):
        mejor = {"ruta": None, "costo": INF, "rotacion": None}
        factibles = 0
        for r in range(len(sec)):
            ruta = sec[r:] + sec[:r]
            costo = evaluar_exacto(P, ruta)
            if costo == INF:
                continue
            factibles += 1
            if costo < mejor["costo"] - EPS:
                mejor = {"ruta": ruta, "costo": costo, "rotacion": r}
        direcciones.append({"direccion": "tsp" if d == 0 else "inversa", **mejor, "factibles": factibles})
    return {"tsp": ciclo, "direcciones": direcciones}


# ------------------------------ ILS, ITS y resolución de una réplica

def _sin_tiempo(B):
    """True si ya se cortó la búsqueda o se pasó el plazo (no empieza otra iteración)."""
    if not B.agotado and B.plazo is not None and time.perf_counter() > B.plazo:
        B.agotado = True
    return B.agotado


def ils(B, inicial, iteraciones, aleatorios):
    """Algoritmo 4.2 (ILS): perturbación de la mejor ruta y búsqueda local, N_iter veces."""
    mejor_ruta, mejor_costo = inicial, B.exacto(inicial)
    traza, marcas = [], []
    for it in range(iteraciones):
        if _sin_tiempo(B):
            break
        ruta = perturbar(B, mejor_ruta, aleatorios)
        ruta, costo = busqueda_local_ils(B, ruta, B.exacto(ruta))
        if costo < mejor_costo - EPS:
            mejor_ruta, mejor_costo = ruta, costo
        traza.append(mejor_costo)
        marcas.append(time.perf_counter())
    return {"ruta": mejor_ruta, "costo": mejor_costo, "traza": traza, "marcas": marcas}


def its(B, inicial, iteraciones, pasos, aleatorios):
    """Algoritmo 4.3 (ITS): como ILS, con una búsqueda tabú de `pasos` pasos en vez de la búsqueda
    local. El número de iteraciones y el de pasos tabú van por separado (en
    lote_heuristicas_trppdh3.py los dos son ⌊√N_iter⌋)."""
    mejor_ruta, mejor_costo = inicial, B.exacto(inicial)
    traza, marcas = [], []
    for _ in range(iteraciones):
        if _sin_tiempo(B):
            break
        ruta = perturbar(B, mejor_ruta, aleatorios)
        ruta, costo = tabu(B, ruta, B.exacto(ruta), pasos)
        if costo < mejor_costo - EPS:
            mejor_ruta, mejor_costo = ruta, costo
        traza.append(mejor_costo)
        marcas.append(time.perf_counter())
    return {"ruta": mejor_ruta, "costo": mejor_costo, "traza": traza, "marcas": marcas}


def resolver_erdogan(instancia, clave, semilla):
    """ILS o ITS desde las dos soluciones de 2 fases (versión 2dir de Erdoğan); se informa la mejor.
    Mide la convergencia como lote_heuristicas_trppdh3.py: la iteración y el momento en que se
    alcanzó por primera vez la mejor Σ D informada (iteración 0 si ya era una solución inicial).
    El tiempo y las iteraciones que quedan se reparten por igual entre las corridas que faltan."""
    alg = ALGORITMOS[clave]
    inicio = time.perf_counter()
    P = Problema(instancia)
    n_rand = max(1, math.floor(0.1 * P.n + 0.5))
    inicial = dos_fases(P)
    segundos_inicial = time.perf_counter() - inicio
    B = Busqueda(P, alg["evaluacion"], crear_azar(semilla))

    validas = [d for d in inicial["direcciones"] if d["ruta"] is not None]
    if not validas:
        raise ValueError("Ninguna rotación del ciclo TSP respeta la capacidad Q")
    corridas, agotado, hechas = [], False, 0
    for k, d in enumerate(validas):
        faltan = len(validas) - k
        ahora = time.perf_counter()
        B.plazo = ahora + (inicio + LIMITE_TIEMPO - ahora) / faltan
        B.agotado = False
        cupo = (ITERACIONES_MAX - hechas) // faltan
        if alg["metodo"] == "ils":
            res = ils(B, d["ruta"], cupo, n_rand)
        else:
            res = its(B, d["ruta"], cupo, PASOS_TABU, n_rand)
        hechas += len(res["traza"])
        agotado = agotado or B.agotado
        corridas.append({"direccion": d["direccion"], "inicial": d["costo"], **res})
    mejor = corridas[0]
    for otra in corridas[1:]:
        if otra["costo"] < mejor["costo"] - EPS:
            mejor = otra
    costo, politica = evaluar_exacto(P, mejor["ruta"], True)
    segundos = time.perf_counter() - inicio

    iteracion_mejor, segundos_mejor, previas = 0, segundos_inicial, 0
    for c in corridas:
        if c is mejor:
            if c["inicial"] > c["costo"] + EPS:
                k = next(k for k, x in enumerate(c["traza"]) if x <= c["costo"] + EPS)
                iteracion_mejor = previas + k + 1
                segundos_mejor = c["marcas"][k] - inicio
            break
        previas += len(c["traza"])
    segundos_busqueda = segundos - segundos_inicial
    return {
        "clave": clave,
        "ruta": [0, *map(int, mejor["ruta"]), 0],
        "politica": politica,
        "objetivo": costo,
        "inicial": min(d["costo"] for d in validas),
        "segundos": segundos,
        "segundos_inicial": segundos_inicial,
        "segundos_busqueda": segundos_busqueda,
        "iteraciones": hechas,
        "segundos_por_iteracion": segundos_busqueda / hechas if hechas else None,
        "iteracion_mejor": iteracion_mejor,
        "segundos_mejor": segundos_mejor,
        "tiempo_agotado": agotado,
        "evaluaciones": dict(B.cuenta),
        "parametros": {
            "evaluacion": alg["evaluacion"], "metodo": alg["metodo"], "direcciones": 2,
            "limite_tiempo": LIMITE_TIEMPO, "iteraciones_max": ITERACIONES_MAX,
            "iteraciones_tabu": PASOS_TABU if alg["metodo"] == "its" else None,
            "tenencia_tabu": max(1, math.floor(0.5 * P.n)) if alg["metodo"] == "its" else None,
            "movimientos_aleatorios": n_rand, "semilla": semilla,
        },
        "tsp": inicial["tsp"],
        "corridas": [{"direccion": c["direccion"], "inicial": c["inicial"], "final": c["costo"],
                      "ruta": [0, *map(int, c["ruta"]), 0], "traza": c["traza"],
                      "tiempos": [m - inicio for m in c["marcas"]]} for c in corridas],
    }


def resolver(instancia, clave, semilla):
    """Corre una metaheurística sobre una instancia con una semilla y los topes de la corrida."""
    alg = ALGORITMOS[clave]
    if alg["familia"] == "hornstra":
        return {"clave": clave, **alns(instancia, alg["evaluacion"], semilla, LIMITE_TIEMPO, ITERACIONES_MAX)}
    return resolver_erdogan(instancia, clave, semilla)


# ------------------------------ Instancias ------------------------------

def instancias_de(n, sufijo):
    """Instancias de Instancias/ con ese n y sufijo, por id y h."""
    patron = re.compile(rf"vigo_n{n}_id(\d+)_h([\d.]+){'_' + sufijo if sufijo else ''}\.json$")
    encontradas = []
    for archivo in CARPETA_INSTANCIAS.glob(f"vigo_n{n}_id*.json"):
        m = patron.match(archivo.name)
        if m:
            encontradas.append((int(m.group(1)), float(m.group(2)), archivo))
    return [json.loads(a.read_text(encoding="utf-8")) for _, _, a in sorted(encontradas)]


def banco_de(nombre):
    return "Erdogan" if nombre.endswith("_Erdogan") else "Battarra"


# ------------------------------ JSON ------------------------------

def _r6(x):
    return None if x is None else round(x, 6)


def etiqueta():
    """Topes de la corrida, para el nombre del Excel y de la carpeta de JSON."""
    return f"metaheuristicas_{LIMITE_TIEMPO:g}s_{ITERACIONES_MAX}it"


def texto_parada():
    return f"{LIMITE_TIEMPO:g} s o {ITERACIONES_MAX} iteraciones por réplica, lo que pase primero"


def archivo_json(clave, nombre):
    return CARPETA_SALIDA / etiqueta() / clave / f"{nombre}.json"


def guardar_si_mejora(instancia, res):
    """Escribe <etiqueta>/<algoritmo>/<instancia>.json si esta réplica mejora la guardada."""
    archivo = archivo_json(res["clave"], instancia["nombre"])
    if archivo.exists():
        guardada = json.loads(archivo.read_text(encoding="utf-8"))["solucion"]["objetivo"]
        if res["objetivo"] >= guardada - EPS:
            return False
    alg = ALGORITMOS[res["clave"]]
    solucion = {
        "ruta": res["ruta"],
        "politica": res["politica"],
        "estado": "HEURISTICA",
        "objetivo": _r6(res["objetivo"]),
        "inicial": _r6(res["inicial"]),
        "segundos": _r6(res["segundos"]),
        "segundos_inicial": _r6(res["segundos_inicial"]),
        "segundos_total": _r6(res["segundos"]),
        "segundos_busqueda": _r6(res["segundos_busqueda"]),
        "iteraciones": res["iteraciones"],
        "segundos_por_iteracion": _r6(res["segundos_por_iteracion"]),
        "iteracion_mejor": res["iteracion_mejor"],
        "segundos_mejor": _r6(res["segundos_mejor"]),
        "tiempo_agotado": res["tiempo_agotado"],
        "evaluaciones": res["evaluaciones"],
    }
    if alg["familia"] == "hornstra":
        solucion["mejoras"] = [[it, _r6(t), _r6(z)] for it, t, z in res["mejoras"]]
        solucion["operadores"] = res["operadores"]
    else:
        solucion["tsp"] = res["tsp"]
        solucion["corridas"] = [{**c, "inicial": _r6(c["inicial"]), "final": _r6(c["final"]),
                                 "traza": [_r6(x) for x in c["traza"]],
                                 "tiempos": [_r6(x) for x in c["tiempos"]]} for c in res["corridas"]]
    salida = {
        "formato": FORMATO,
        "generado": datetime.now().isoformat(timespec="seconds"),
        "algoritmo": {
            "clave": res["clave"],
            "nombre": alg["nombre"],
            "parametros": {"familia": alg["familia"], **res["parametros"], "parada": texto_parada(),
                           "motor": MOTOR},
        },
        "instancia": instancia,
        "solucion": solucion,
    }
    archivo.parent.mkdir(parents=True, exist_ok=True)
    temporal = archivo.with_suffix(".tmp")
    temporal.write_text(json.dumps(salida, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(temporal, archivo)
    return True


# ------------------------------ Excel ------------------------------

NUM = "#,##0.00"
PCT = "0.00%"
ENTERO = "#,##0"
SEG = "#,##0.000"
TOL = 1e-6   # diferencia relativa para alcanzar la BKS

# Hoja de réplicas, una fila por instancia × algoritmo × réplica: (clave, encabezado, formato,
# ancho). Mismos encabezados que heuristicas_erdogan.xlsx y heuristicas_alns.xlsx.
COLUMNAS = [
    ("banco", "Banco", None, 10),
    ("instancia", "Instancia", None, 30),
    ("n", "N", None, 6),
    ("id", "ID", None, 6),
    ("h", "h", None, 9),
    ("algoritmo", "Algoritmo", None, 15),
    ("replica", "Réplica", None, 8),
    ("semilla", "Semilla", None, 8),
    ("costo", "Costo", NUM, 12),
    ("segundos", "Tiempo (s)", SEG, 11),
    ("segundos_inicial", "Tiempo 2 fases (s)", SEG, 11),
    ("segundos_busqueda", "Tiempo búsqueda (s)", SEG, 11),
    ("iteraciones", "Iteraciones", ENTERO, 11),
    ("segundos_por_iteracion", "Tiempo por iteración (s)", SEG, 12),
    ("iteracion_mejor", "Iteración del mejor", ENTERO, 11),
    ("segundos_mejor", "Tiempo al mejor (s)", SEG, 11),
    ("evaluaciones_exactas", "Evaluaciones exactas", ENTERO, 13),
    ("evaluaciones_heuristicas", "Evaluaciones heurísticas", ENTERO, 13),
    ("n_iter", "N_iter", None, 7),
    ("tiempo_agotado", "Cortada por tiempo", None, 10),
    ("motor", "Motor", None, 24),
    ("fecha", "Fecha", "yyyy-mm-dd hh:mm", 17),
    ("ruta", "Ruta", None, 40),
    ("politica", "Política (1 = P1, 0 = P2)", None, 30),
    ("inicial", "Costo solución inicial", NUM, 12),
]
CLAVES = [c[0] for c in COLUMNAS]
HOJA_REPLICAS = "Heurísticas y metaheurísticas"

POR_INSTANCIA = [("costo_prom", "Costo Promedio", NUM, 12), ("costo_mejor", "Mejor Costo", NUM, 12),
                 ("gap_prom", "GAP Promedio", PCT, 10), ("gap_mejor", "GAP Mejor Costo", PCT, 10),
                 ("t_prom", "Tiempo Promedio (s)", SEG, 11),
                 ("t_mejor", "Tiempo Promedio a la Mejor (s)", SEG, 12),
                 ("iter_prom", "Iteraciones Promedio", ENTERO, 11),
                 ("cortadas", "Cortadas por tiempo", ENTERO, 9), ("replicas", "Réplicas", ENTERO, 9)]
POR_N = [("gap_prom", "GAP prom.", PCT, 10), ("gap_mejor", "GAP mejor costo prom.", PCT, 11),
         ("t_prom", "Tiempo prom. (s)", SEG, 11), ("t_mejor", "Tiempo prom. mejor solución (s)", SEG, 12),
         ("iter_prom", "Iteraciones prom.", ENTERO, 11), ("alcanza", "Alcanza la BKS (veces)", ENTERO, 10),
         ("cortadas", "Cortadas por tiempo", ENTERO, 9), ("replicas", "Réplicas", ENTERO, 9)]

DEFINICIONES = [
    ("BKS", "Best known solution de esta corrida: menor Σ Dᵢ entre el mejor costo (en sus réplicas) de las 6 "
            "metaheurísticas. No incluye Gurobi ni las corridas con otros topes."),
    ("Origen BKS", "Metaheurísticas que alcanzan el BKS (diferencia relativa ≤ 1E-6)."),
    ("Costo Promedio", "Σ Dᵢ promedio de las réplicas hechas."),
    ("Mejor Costo", "Menor Σ Dᵢ entre las réplicas hechas; su ruta es la del JSON."),
    ("GAP Promedio", "(Costo Promedio − BKS) / BKS."),
    ("GAP Mejor Costo", "(Mejor Costo − BKS) / BKS. 0 % = la metaheurística alcanza el BKS."),
    ("Tiempo Promedio (s)", "Tiempo total de la réplica (solución inicial + búsqueda), promedio de las réplicas. "
                            "Como mucho el límite de tiempo (más la evaluación final)."),
    ("Tiempo Promedio a la Mejor (s)", "Promedio de Tiempo al mejor (s) de la hoja de réplicas: segundos desde el "
                                       "inicio hasta que encontró la solución que entregó."),
    ("Iteraciones Promedio", "Iteraciones del ciclo principal hechas por réplica (como mucho el tope). ILS: "
                             "perturbación + búsqueda local; ITS: perturbación + búsqueda tabú; ALNS: destruir + "
                             "reparar. En ILS e ITS suma las corridas desde las dos soluciones iniciales."),
    ("Cortadas por tiempo", "Réplicas que se detuvieron por el límite de tiempo antes de completar el tope de "
                            "iteraciones (en ILS e ITS, en al menos uno de los dos sentidos)."),
    ("Réplicas", "Réplicas hechas de las previstas."),
    ("Alcanza la BKS (veces)", "Hoja Resumen: instancias en que la mejor réplica de la metaheurística alcanza el BKS."),
    ("Resumen", "GAP prom. y GAP mejor costo prom.: promedio sobre las instancias de ese banco y N. Tiempos e "
                "iteraciones: promedio sobre todas sus réplicas. Cortadas y Réplicas: suma."),
    ("Tiempo 2 fases (s)", "Hoja de réplicas: tiempo de la solución inicial. ILS e ITS: heurística de 2 fases; "
                           "ALNS: clientes en orden al azar, cada uno en su mejor posición factible."),
    ("Iteración del mejor", "Hoja de réplicas: iteración en que se alcanzó por primera vez el costo informado "
                            "(0 = la solución inicial)."),
    ("N_iter", "Hoja de réplicas: tope de iteraciones de la réplica."),
    ("Costo solución inicial", "Hoja de réplicas: Σ Dᵢ de la solución inicial (ILS e ITS: la mejor de las dos de "
                               "2 fases)."),
    ("Evaluaciones", "Rutas evaluadas con el DP exacto (O(n²)) y con la regla heurística (O(n))."),
]

FUENTE = Font(name="Arial", size=10)
NEGRITA = Font(name="Arial", size=10, bold=True)
TITULO = Font(name="Arial", size=12, bold=True)
BLANCA = Font(name="Arial", size=10, bold=True, color="FFFFFF")
AZUL = PatternFill("solid", fgColor="1F3864")
CELESTE = PatternFill("solid", fgColor="D9E1F2")
VERDE = PatternFill("solid", fgColor="E2EFDA")
CENTRO = Alignment(horizontal="center", vertical="center", wrap_text=True)
ARRIBA = Alignment(vertical="top", wrap_text=True)
SEPARADOR = Border(left=Side(style="medium", color="1F3864"))


def _celda(ws, fila, col, valor, fuente=FUENTE, formato=None, relleno=None, alineacion=None):
    c = ws.cell(fila, col, valor)
    c.font = fuente
    if formato:
        c.number_format = formato
    if relleno:
        c.fill = relleno
    if alineacion:
        c.alignment = alineacion
    return c


def _orden(f):
    return f["n"], f["h"], f["id"], list(ALGORITMOS).index(f["algoritmo"]), f["replica"]


def fila_excel(instancia, clave, replica, res):
    ruta = res["ruta"]
    return {
        "banco": banco_de(instancia["nombre"]), "instancia": instancia["nombre"], "n": instancia["n"],
        "id": instancia["id"], "h": instancia["h"], "algoritmo": clave, "replica": replica,
        "semilla": replica, "costo": _r6(res["objetivo"]),
        "segundos": _r6(res["segundos"]), "segundos_inicial": _r6(res["segundos_inicial"]),
        "segundos_busqueda": _r6(res["segundos_busqueda"]), "iteraciones": res["iteraciones"],
        "segundos_por_iteracion": _r6(res["segundos_por_iteracion"]),
        "iteracion_mejor": res["iteracion_mejor"], "segundos_mejor": _r6(res["segundos_mejor"]),
        "evaluaciones_exactas": res["evaluaciones"]["exactas"],
        "evaluaciones_heuristicas": res["evaluaciones"]["heuristicas"], "n_iter": ITERACIONES_MAX,
        "tiempo_agotado": "Sí" if res["tiempo_agotado"] else "No",
        "motor": MOTOR, "fecha": datetime.now().replace(microsecond=0),
        "ruta": "-".join(map(str, ruta)),
        "politica": "".join(str(res["politica"][c]) for c in ruta[1:-1]),
        "inicial": _r6(res["inicial"]),
    }


def _prom(valores):
    valores = [v for v in valores if v is not None]
    return sum(valores) / len(valores) if valores else None


def resumen_instancias(filas):
    """Por instancia: BKS, su origen y las medidas de cada metaheurística sobre sus réplicas."""
    grupos = {}
    for f in sorted(filas.values(), key=_orden):
        grupos.setdefault(f["instancia"], {"fila": f, "algoritmos": {}})["algoritmos"] \
            .setdefault(f["algoritmo"], []).append(f)
    resumen = []
    for g in grupos.values():
        mejores = {clave: min(r["costo"] for r in reps) for clave, reps in g["algoritmos"].items()}
        bks = min(mejores.values())
        origen = [ALGORITMOS[c]["corto"] for c in ALGORITMOS
                  if c in mejores and abs(mejores[c] - bks) <= TOL * max(1.0, abs(bks))]
        medidas = {}
        for clave, reps in g["algoritmos"].items():
            prom = _prom([r["costo"] for r in reps])
            medidas[clave] = {
                "costo_prom": prom, "costo_mejor": mejores[clave],
                "gap_prom": (prom - bks) / bks, "gap_mejor": (mejores[clave] - bks) / bks,
                "t_prom": _prom([r["segundos"] for r in reps]),
                "t_mejor": _prom([r["segundos_mejor"] for r in reps]),
                "iter_prom": _prom([r["iteraciones"] for r in reps]),
                "cortadas": sum(r["tiempo_agotado"] == "Sí" for r in reps),
                "replicas": len(reps),
            }
        resumen.append({"fila": g["fila"], "bks": bks, "origen": ", ".join(origen), "medidas": medidas,
                        "reps": g["algoritmos"]})
    return resumen


def encabezados(ws, bloques, fila):
    """Títulos de bloque (fila) y de columna (fila + 1); devuelve la columna en que empieza cada bloque."""
    col, inicios = 1, []
    for titulo, columnas in bloques:
        inicios.append(col)
        ws.merge_cells(start_row=fila, start_column=col, end_row=fila, end_column=col + len(columnas) - 1)
        _celda(ws, fila, col, titulo, BLANCA, relleno=AZUL, alineacion=CENTRO)
        for k, (_, texto, _, ancho) in enumerate(columnas):
            _celda(ws, fila + 1, col + k, texto, NEGRITA, relleno=CELESTE, alineacion=CENTRO)
            ws.column_dimensions[get_column_letter(col + k)].width = ancho
        col += len(columnas)
    ws.row_dimensions[fila + 1].height = 40
    return inicios, col - 1


def hoja_resumen(ws, resumen):
    ws.title = "Resumen"
    _celda(ws, 1, 1, f"TRPPD-H3 · 6 metaheurísticas con parada en {texto_parada()} · {MOTOR}", TITULO)
    _celda(ws, 2, 1, "Promedios por banco y N sobre las instancias con réplicas. La BKS es la mejor de estas 6 "
                     "metaheurísticas (ver Definiciones).")
    fijas = [("banco", "Banco", None, 10), ("n", "N", None, 6), ("instancias", "Instancias", ENTERO, 10)]
    inicios, _ = encabezados(ws, [("Instancias", fijas)] + [(a["corto"], POR_N) for a in ALGORITMOS.values()], 4)
    grupos = {}
    for inst in resumen:
        grupos.setdefault((inst["fila"]["banco"], inst["fila"]["n"]), []).append(inst)
    r = 5
    for (banco, n), insts in sorted(grupos.items(), key=lambda g: (g[0][1], g[0][0])):
        r += 1
        for k, valor in enumerate([banco, n, len(insts)], 1):
            _celda(ws, r, k, valor, formato=ENTERO if k == 3 else None)
        for inicio, clave in zip(inicios[1:], ALGORITMOS):
            con = [i for i in insts if clave in i["medidas"]]
            if not con:
                continue
            reps = [f for i in con for f in i["reps"][clave]]
            valores = {
                "gap_prom": _prom([i["medidas"][clave]["gap_prom"] for i in con]),
                "gap_mejor": _prom([i["medidas"][clave]["gap_mejor"] for i in con]),
                "t_prom": _prom([f["segundos"] for f in reps]),
                "t_mejor": _prom([f["segundos_mejor"] for f in reps]),
                "iter_prom": _prom([f["iteraciones"] for f in reps]),
                "alcanza": sum(i["medidas"][clave]["gap_mejor"] <= TOL for i in con),
                "cortadas": sum(f["tiempo_agotado"] == "Sí" for f in reps),
                "replicas": len(reps),
            }
            for k, (campo, _, formato, _) in enumerate(POR_N):
                _celda(ws, r, inicio + k, valores[campo], formato=formato)
    for inicio in inicios[1:]:
        for fila in range(4, r + 1):
            ws.cell(fila, inicio).border = SEPARADOR
    ws.freeze_panes = "D6"


def hoja_resultados(ws, resumen):
    fijas = [("banco", "Banco", None, 10), ("instancia", "Instancia", None, 30), ("n", "N", None, 6),
             ("id", "ID", None, 6), ("h", "h", None, 9)]
    bloques = ([("Instancia", fijas), ("Mejor solución conocida", [("bks", "BKS", NUM, 12),
                                                                    ("origen", "Origen BKS", None, 30)])]
               + [(a["corto"], POR_INSTANCIA) for a in ALGORITMOS.values()])
    inicios, ultima_col = encabezados(ws, bloques, 1)
    for r, inst in enumerate(resumen, 3):
        for k, (clave, _, _, _) in enumerate(fijas, 1):
            _celda(ws, r, k, inst["fila"][clave])
        _celda(ws, r, inicios[1], inst["bks"], formato=NUM)
        _celda(ws, r, inicios[1] + 1, inst["origen"])
        for inicio, clave in zip(inicios[2:], ALGORITMOS):
            m = inst["medidas"].get(clave)
            if m is None:
                continue
            # En verde, las metaheurísticas que alcanzan el BKS con su mejor réplica
            relleno = VERDE if m["gap_mejor"] <= TOL else None
            for k, (campo, _, formato, _) in enumerate(POR_INSTANCIA):
                _celda(ws, r, inicio + k, m[campo], formato=formato, relleno=relleno)
    for inicio in inicios[1:]:
        for r in range(1, len(resumen) + 3):
            ws.cell(r, inicio).border = SEPARADOR
    ws.freeze_panes = "F3"
    ws.auto_filter.ref = f"A2:{get_column_letter(ultima_col)}{max(len(resumen) + 2, 3)}"


def hoja_replicas(ws, filas):
    """Una fila por réplica, con todos los datos; el script la relee al reanudar."""
    for col, (_, encabezado, _, ancho) in enumerate(COLUMNAS, 1):
        _celda(ws, 1, col, encabezado, BLANCA, relleno=AZUL, alineacion=CENTRO)
        ws.column_dimensions[get_column_letter(col)].width = ancho
    ws.row_dimensions[1].height = 40
    for r, f in enumerate(sorted(filas.values(), key=_orden), 2):
        for col, (clave, _, formato, _) in enumerate(COLUMNAS, 1):
            _celda(ws, r, col, f[clave], formato=formato)
    ws.freeze_panes = "C2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(COLUMNAS))}{max(len(filas) + 1, 2)}"


def hoja_definiciones(ws, filas):
    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["B"].width = 100
    _celda(ws, 1, 1, "TRPPD-H3 · ILS, ITS y ALNS con el mismo criterio de parada", TITULO)
    ns = sorted({f["n"] for f in filas.values()})
    motores = sorted({f["motor"] for f in filas.values()})
    fechas = sorted(f["fecha"] for f in filas.values() if f["fecha"])
    parametros = [
        ("Parada", texto_parada() + ". El tiempo cuenta la solución inicial, que se termina aunque pase el plazo."),
        ("Iteraciones", f"ILS: perturbación + búsqueda local; ITS: perturbación + búsqueda tabú de {PASOS_TABU} "
                        f"pasos (tenencia ⌊0,5·n⌋); ALNS: destruir + reparar. ILS e ITS parten de las dos "
                        f"soluciones de 2 fases y hacen {ITERACIONES_MAX // 2} desde cada una (el tiempo y las "
                        "iteraciones que sobran de la primera pasan a la segunda)."),
        ("ILS / ITS", "Erdoğan et al. (2012), Algoritmos 4.2 y 4.3, como en lote_heuristicas_trppdh3.py: relocate "
                      "y 2-opt con mejor mejora, N_rand = round(0,1·n) movimientos al azar por perturbación."),
        ("ALNS", f"Hornstra et al. (2020), Algoritmo 1, como en lote_alns_trppdh3.py: q al azar entre "
                 f"{Q_MIN:.0%} y {Q_MAX:.0%} de n, p = {ALEATORIEDAD}, σ = {SIGMA}, reinicio de pesos cada "
                 f"{REINICIO_PESOS} iteraciones. La temperatura baja de T0 a {TEMPERATURA_FINAL:.1%} de T0 según "
                 "el tope (tiempo o iteraciones) que esté más cerca de cumplirse."),
        ("Evaluación", "Exacta: DP de Erdoğan et al. (O(n²)). Heurística: regla del umbral (O(n)) para elegir "
                       "vecinos; la solución elegida y la final se evalúan con el DP exacto."),
        ("Instancias", "N ≤ 25 sin sufijo y N ≥ 30 del banco de Erdogan; ID 1 a 10; h = 0,1 / 0,5 / 1 con N ≤ 60 "
                       "y h = 20/N con N ≥ 80"),
        ("N corridos", ", ".join(map(str, ns)) or "—"),
        ("Réplicas", f"semillas {REPLICAS.start} a {REPLICAS.stop - 1} (la réplica r usa la semilla r)"),
        ("Motor", ", ".join(motores) or MOTOR),
        ("Corrido entre", f"{fechas[0]:%Y-%m-%d %H:%M} y {fechas[-1]:%Y-%m-%d %H:%M}" if fechas else "—"),
        ("JSON", f"{etiqueta()}/<algoritmo>/<instancia>.json: la mejor réplica de cada metaheurística"),
    ]
    r = 3
    for nombre, valor in parametros:
        _celda(ws, r, 1, nombre, NEGRITA, alineacion=ARRIBA)
        _celda(ws, r, 2, valor, alineacion=Alignment(horizontal="left", vertical="top", wrap_text=True))
        r += 1
    r += 1
    _celda(ws, r, 1, "Columna", BLANCA, relleno=AZUL)
    _celda(ws, r, 2, "Definición", BLANCA, relleno=AZUL)
    for nombre, texto in DEFINICIONES:
        r += 1
        _celda(ws, r, 1, nombre, NEGRITA, alineacion=ARRIBA)
        _celda(ws, r, 2, texto, alineacion=ARRIBA)
    r += 2
    _celda(ws, r, 1, None, relleno=VERDE)
    _celda(ws, r, 2, "Hoja Resultados: la metaheurística alcanza el BKS con su mejor réplica.", alineacion=ARRIBA)


@contextmanager
def candado(archivo, abandono=60):
    """Turno exclusivo para leer y reescribir un archivo entre procesos en paralelo."""
    bloqueo = archivo.with_name(f"{archivo.name}.lock")
    while True:
        try:
            fd = os.open(bloqueo, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except FileExistsError:
            # Candado de un proceso que se cortó mientras escribía
            try:
                if time.time() - bloqueo.stat().st_mtime > abandono:
                    bloqueo.unlink()
            except FileNotFoundError:
                pass
            time.sleep(0.2)
    try:
        yield
    finally:
        os.close(fd)
        bloqueo.unlink(missing_ok=True)


def leer_excel(archivo):
    """Réplicas de un Excel anterior, por (instancia, algoritmo, réplica)."""
    if not archivo.exists():
        return {}
    wb = load_workbook(archivo, read_only=True)
    try:
        filas_hoja = wb[HOJA_REPLICAS].iter_rows(values_only=True)
        if list(next(filas_hoja)) != [c[1] for c in COLUMNAS]:
            raise SystemExit(f"{archivo} tiene otras columnas; renómbralo o bórralo para empezar")
        filas = [dict(zip(CLAVES, valores)) for valores in filas_hoja]
    finally:
        wb.close()
    return {(f["instancia"], f["algoritmo"], f["replica"]): f for f in filas if f["instancia"]}


def guardar_excel(filas, archivo):
    """Reescribe el Excel con estas réplicas y las que otros procesos ya guardaron; devuelve todas.
    Si está abierto en Excel, avisa y se reintenta en la siguiente escritura."""
    archivo.parent.mkdir(parents=True, exist_ok=True)
    with candado(archivo):
        filas = {**leer_excel(archivo), **filas}
        resumen = resumen_instancias(filas)
        wb = Workbook()
        hoja_resumen(wb.active, resumen)
        hoja_resultados(wb.create_sheet("Resultados"), resumen)
        hoja_replicas(wb.create_sheet(HOJA_REPLICAS), filas)
        hoja_definiciones(wb.create_sheet("Definiciones"), filas)
        temporal = archivo.with_name(f"{archivo.stem}_tmp.xlsx")
        try:
            wb.save(temporal)
            os.replace(temporal, archivo)
        except PermissionError:
            print(f"  ! No se pudo escribir {archivo.name} (¿abierto en Excel?); se reintenta en la siguiente "
                  "escritura")
    return filas


# ------------------------------ Lote ------------------------------

def archivo_excel():
    return CARPETA_SALIDA / f"{etiqueta()}.xlsx"


def _terminar(_senal, _marco):
    """SIGTERM (p. ej. fin del tiempo de un trabajo SLURM): se detiene como con Ctrl+C."""
    raise KeyboardInterrupt


def correr(tamanos, algoritmos, replicas, ids):
    """Por N, instancia, metaheurística y réplica; False si se detuvo antes de terminar."""
    excel = archivo_excel()
    sufijo = dict(TAMANOS)
    instancias = [inst for n in tamanos for inst in instancias_de(n, sufijo[n]) if inst["id"] in ids]
    if not instancias:
        raise FileNotFoundError(f"No hay instancias con N = {_texto_n(tamanos)} en {CARPETA_INSTANCIAS}")
    filas = leer_excel(excel) if REANUDAR else {}
    total = len(instancias) * len(algoritmos) * len(replicas)
    hechas = sum((inst["nombre"], a, r) in filas for inst in instancias for a in algoritmos for r in replicas)
    print(f"Metaheurísticas, N = {_texto_n(tamanos)}: {len(instancias)} instancias × {len(algoritmos)} "
          f"algoritmos × {len(replicas)} réplicas; parada: {texto_parada()}; {MOTOR}")
    print(f"Excel: {excel}" + (f"  ({hechas} de {total} réplicas ya hechas)" if hechas else ""))

    k = hechas
    nuevas = 0
    ultimo_guardado = time.monotonic()
    try:
        for inst in instancias:
            for clave in algoritmos:
                pendientes = [r for r in replicas if (inst["nombre"], clave, r) not in filas]
                if not pendientes:
                    continue
                print(f"\n=== {ALGORITMOS[clave]['corto']} | Banco {banco_de(inst['nombre'])} | N = {inst['n']} | "
                      f"h = {inst['h']:g} | ID = {inst['id']}   ({inst['nombre']})")
                for r in pendientes:
                    k += 1
                    print(f"  {datetime.now():%H:%M}  [{k}/{total}] réplica {r:<3} ", end="", flush=True)
                    res = resolver(inst, clave, semilla=r)
                    print(f"Σ D = {res['objetivo']:<12.2f} {res['segundos']:9.2f} s  {res['iteraciones']:>5} "
                          f"iteraciones  mejor a los {res['segundos_mejor']:.2f} s"
                          + ("  (cortada por tiempo)" if res["tiempo_agotado"] else ""))
                    archivo_json(clave, inst["nombre"]).parent.mkdir(parents=True, exist_ok=True)
                    with candado(archivo_json(clave, inst["nombre"])):
                        guardar_si_mejora(inst, res)
                    filas[inst["nombre"], clave, r] = fila_excel(inst, clave, r, res)
                    nuevas += 1
                    if time.monotonic() - ultimo_guardado >= GUARDAR_CADA:
                        filas = guardar_excel(filas, excel)
                        ultimo_guardado, nuevas = time.monotonic(), 0
    except KeyboardInterrupt:
        if nuevas:
            guardar_excel(filas, excel)
        print("\nDetenido. El Excel tiene las réplicas terminadas; vuelve a ejecutar el script para seguir.")
        return False
    guardar_excel(filas, excel)
    print(f"\nListo: {excel}")
    return True


# --------------------------- Argumentos ---------------------------

USO = f"""Uso: python script_metaheuristicas.py <N> [--alg a,b] [--replicas 1-10] [--id 1-10]
                                       [--tiempo {LIMITE_TIEMPO}] [--iter {ITERACIONES_MAX}]

  <N>          all = N 5, 10, 15, 20, 25, 30, 40, 50, 60, 80, 100, ..., 200,
               o un valor (80), varios (80,100) o un rango (80-120)
  --alg        metaheurísticas, separadas por comas: {', '.join(ALGORITMOS)} (por defecto, las 6)
  --replicas   réplicas (la réplica r usa la semilla r): 3, 1,5 o 1-10 (por defecto, 1-10)
  --id         instancias de e_vigo: 3, 1,4 o 1-10 (por defecto, 1-10)
  --tiempo     límite de tiempo por réplica en segundos (por defecto, {LIMITE_TIEMPO})
  --iter       tope de iteraciones por réplica (por defecto, {ITERACIONES_MAX})

Ejemplos:
  python script_metaheuristicas.py all
  python script_metaheuristicas.py 80
  python script_metaheuristicas.py 200 --alg ils_exacto,alns_exacto --replicas 3-4 --id 1
  python script_metaheuristicas.py 10 --id 1 --replicas 1 --tiempo 5 --iter 50"""


def _texto_n(valores):
    return ", ".join(map(str, valores))


def leer_lista(texto, permitidos, nombre="N"):
    """Valores sueltos y rangos, p. ej. "80,100" o "80-120", entre los permitidos."""
    elegidos = set()
    for parte in re.sub(r"\s*-\s*", "-", texto).replace(",", " ").split():
        desde, _, hasta = parte.partition("-")
        if not desde.isdigit() or not (hasta or desde).isdigit():
            raise ValueError(f"'{parte}' no es un valor ni un rango de {nombre} (ejemplo: 80-120)")
        desde, hasta = sorted((int(desde), int(hasta or desde)))
        for v in (desde, hasta):
            if v not in permitidos:
                raise ValueError(f"{nombre} = {v} no es válido; usa {_texto_n(permitidos)}")
        elegidos.update(v for v in permitidos if desde <= v <= hasta)
    if not elegidos:
        raise ValueError(f"falta {nombre}")
    return sorted(elegidos)


def leer_argumentos(argumentos):
    """(tamaños, algoritmos, réplicas, ids, tiempo, iteraciones) a partir de los argumentos."""
    posicionales, opciones = [], {}
    k = 0
    while k < len(argumentos):
        a = argumentos[k]
        if a.startswith("--"):
            if k + 1 >= len(argumentos):
                raise ValueError(f"falta el valor de {a}")
            opciones[a] = argumentos[k + 1]
            k += 2
        else:
            posicionales.append(a)
            k += 1
    desconocidas = set(opciones) - {"--alg", "--replicas", "--id", "--tiempo", "--iter"}
    if desconocidas:
        raise ValueError(f"opción desconocida: {', '.join(sorted(desconocidas))}")
    if not posicionales:
        raise ValueError("falta N")
    todos = [n for n, _ in TAMANOS]
    texto = " ".join(posicionales)
    tamanos = todos if texto.lower() == "all" else leer_lista(texto, todos)
    algoritmos = list(ALGORITMOS)
    if "--alg" in opciones:
        pedidos = [a.strip() for a in opciones["--alg"].split(",") if a.strip()]
        malos = [a for a in pedidos if a not in ALGORITMOS]
        if malos:
            raise ValueError(f"algoritmos desconocidos: {', '.join(malos)}")
        algoritmos = [a for a in ALGORITMOS if a in pedidos]
    replicas = (leer_lista(opciones["--replicas"], list(REPLICAS), "réplica")
                if "--replicas" in opciones else list(REPLICAS))
    ids = set(leer_lista(opciones["--id"], list(IDS), "ID") if "--id" in opciones else IDS)
    try:
        tiempo = float(opciones.get("--tiempo", LIMITE_TIEMPO))
        iteraciones = int(opciones.get("--iter", ITERACIONES_MAX))
    except ValueError:
        raise ValueError("--tiempo y --iter tienen que ser números") from None
    if tiempo <= 0 or iteraciones <= 0:
        raise ValueError("--tiempo y --iter tienen que ser positivos")
    return tamanos, algoritmos, replicas, ids, tiempo, iteraciones


def main():
    global LIMITE_TIEMPO, ITERACIONES_MAX
    # Avance visible aunque se redirija a un archivo; «?» en vez de error si la consola no tiene Σ
    sys.stdout.reconfigure(line_buffering=True, errors="replace")
    try:
        tamanos, algoritmos, replicas, ids, LIMITE_TIEMPO, ITERACIONES_MAX = leer_argumentos(sys.argv[1:])
    except ValueError as error:
        raise SystemExit(f"Error: {error}\n\n{USO}")
    signal.signal(signal.SIGTERM, _terminar)
    try:
        completo = correr(tamanos, algoritmos, replicas, ids)
    except FileNotFoundError as error:
        raise SystemExit(f"Error: {error}")
    raise SystemExit(0 if completo else 1)


if __name__ == "__main__":
    main()
