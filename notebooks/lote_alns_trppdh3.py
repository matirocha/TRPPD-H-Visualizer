"""Corridas por lote del ALNS de Hornstra et al. (2020) adaptado al TRPPD-H3 (exacto y heurístico).

    python lote_alns_trppdh3.py all       # N = 5 a 200
    python lote_alns_trppdh3.py 80        # solo N = 80 (también 80,100 o 80-120)
    python lote_alns_trppdh3.py 200 --alg alns_exacto --replicas 3-4 --id 1

Instancias (las mismas 340 del resto del proyecto): N = 5, 10, 15, 20 y 25 sin sufijo y N = 30,
40, 50 y 60 del banco de Erdogan, con ID 1 a 10 y h = 0,1 / 0,5 / 1; N = 80, 100, ..., 200 del
banco de Erdogan con h = 20/N.

Cada algoritmo se corre REPLICAS veces por instancia; la réplica r usa la semilla r. Cada réplica
dura LIMITE_TIEMPO segundos (1 hora): el ALNS itera hasta que se acaba el tiempo y queda con la
mejor solución encontrada. Después de cada réplica, en la misma carpeta de este script,

  - reescribe heuristicas_alns.xlsx con todas las réplicas hechas: una fila por instancia (BKS de
    los dos ALNS, costo promedio y mejor, GAP, tiempos e iteraciones), una por réplica y las
    definiciones de cada columna, y
  - guarda la mejor réplica de cada algoritmo en alns/<algoritmo>/<instancia>.json, el formato
    trppdh3-salida/1 que lee la Página Web 1 (copiando la carpeta a Outputs/alns/).

Con REANUDAR = True las réplicas que ya están en el Excel no se repiten. Varios procesos pueden
correr a la vez en la misma carpeta y escriben el mismo Excel sin borrarse filas entre sí.

El script es autónomo: solo necesita la carpeta Instancias/ (junto al script o una carpeta más
arriba) y openpyxl; con NumPy el DP exacto es más rápido y da los mismos números. El algoritmo
(bloque "NÚCLEO ALNS") es una copia exacta del de ALNS_exacto.py, donde está explicada la
adaptación del paper al TRPPD-H3.
"""

import json
import math
import os
import platform
import re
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
LIMITE_TIEMPO = 3600      # segundos por réplica (solución inicial + búsqueda)
ITERACIONES_MAX = None    # tope de iteraciones (25 000 en el paper); None = solo el tiempo
MOSTRAR_MEJORAS = False   # imprime cada vez que mejora la mejor solución de una réplica
REANUDAR = True           # no repite las réplicas que ya están en el Excel
# ==================================================================

# N y sufijo del archivo en Instancias/ (las 340 instancias del proyecto)
TAMANOS = ([(n, "") for n in (5, 10, 15, 20, 25)]
           + [(n, "Erdogan") for n in (30, 40, 50, 60, 80, 100, 120, 140, 160, 180, 200)])
IDS = range(1, 11)

# Del más barato al más caro: así el Excel tiene pronto los resultados del heurístico
ALGORITMOS = {
    "alns_heuristico": {"nombre": "ALNS heurístico · Hornstra et al. (2020)", "corto": "ALNS heurístico",
                        "titulo": "ALNS heurístico", "evaluacion": "heuristica"},
    "alns_exacto": {"nombre": "ALNS exacto · Hornstra et al. (2020)", "corto": "ALNS exacto",
                    "titulo": "ALNS exacto", "evaluacion": "exacta"},
}

CARPETA_SCRIPT = Path(__file__).resolve().parent
# Instancias/ junto al script o una carpeta más arriba (estructura del repositorio)
CARPETA_INSTANCIAS = next((c / "Instancias" for c in (CARPETA_SCRIPT, CARPETA_SCRIPT.parent)
                           if (c / "Instancias").is_dir()), CARPETA_SCRIPT / "Instancias")
CARPETA_SALIDA = CARPETA_SCRIPT   # JSON y Excel, junto a este script
FORMATO = "trppdh3-salida/1"
MOTOR = f"Python {platform.python_version()}" + (f" + NumPy {np.__version__}" if np else "")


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


def resolver(instancia, clave, semilla):
    def aviso(it, segundos, costo):
        print(f"      iteración {it}  {segundos:8.1f} s  Σ D = {costo:.2f}", flush=True)

    res = alns(instancia, ALGORITMOS[clave]["evaluacion"], semilla, LIMITE_TIEMPO, ITERACIONES_MAX,
               aviso if MOSTRAR_MEJORAS else None)
    return {"clave": clave, **res}


# ------------------------------ JSON ------------------------------

def _r6(x):
    return None if x is None else round(x, 6)


def archivo_json(clave, nombre):
    return CARPETA_SALIDA / "alns" / clave / f"{nombre}.json"


def guardar_si_mejora(instancia, res):
    """Escribe alns/<algoritmo>/<instancia>.json si esta réplica mejora la guardada."""
    archivo = archivo_json(res["clave"], instancia["nombre"])
    if archivo.exists():
        guardada = json.loads(archivo.read_text(encoding="utf-8"))["solucion"]["objetivo"]
        if res["objetivo"] >= guardada - EPS:
            return False
    salida = {
        "formato": FORMATO,
        "generado": datetime.now().isoformat(timespec="seconds"),
        "algoritmo": {
            "clave": res["clave"],
            "nombre": ALGORITMOS[res["clave"]]["nombre"],
            "parametros": {"familia": "hornstra", **res["parametros"], "motor": MOTOR},
        },
        "instancia": instancia,
        "solucion": {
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
            "mejoras": [[it, _r6(t), _r6(z)] for it, t, z in res["mejoras"]],
            "evaluaciones": res["evaluaciones"],
            "operadores": res["operadores"],
        },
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

# Hoja de réplicas, una fila por instancia × algoritmo × réplica: (clave, encabezado, formato,
# ancho). Mismos encabezados que heuristicas_erdogan.xlsx, para unirlos al Excel general.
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
POR_ALGORITMO = [("costo_prom", "Costo Promedio", NUM, 12), ("costo_mejor", "Mejor Costo", NUM, 12),
                 ("gap_prom", "GAP Promedio", PCT, 10), ("gap_mejor", "GAP Mejor Costo", PCT, 10),
                 ("t_prom", "Tiempo Promedio (s)", SEG, 11),
                 ("t_iter", "Tiempo Promedio Iteraciones (s)", SEG, 13),
                 ("iter_prom", "Iteraciones Promedio", ENTERO, 11),
                 ("replicas", "Réplicas", ENTERO, 9)]

DEFINICIONES = [
    ("BKS", "Best known solution: menor Σ Dᵢ entre el mejor costo (en sus réplicas) de los dos ALNS."),
    ("Origen BKS", "Algoritmos que alcanzan el BKS (diferencia relativa ≤ 1E-6)."),
    ("Costo Promedio", "Σ Dᵢ promedio de las réplicas hechas."),
    ("Mejor Costo", "Menor Σ Dᵢ entre las réplicas hechas; su ruta es la del JSON."),
    ("GAP Promedio", "(Costo Promedio − BKS) / BKS."),
    ("GAP Mejor Costo", "(Mejor Costo − BKS) / BKS. 0 % = el algoritmo alcanza el BKS."),
    ("Tiempo Promedio (s)", "Tiempo total de la réplica (solución inicial + búsqueda), promedio de las "
                            "réplicas; con el límite de 1 hora, ≈ 3 600 s."),
    ("Tiempo Promedio Iteraciones (s)", "Tiempo de búsqueda dividido por las iteraciones de ALNS (destruir + "
                                        "reparar + búsqueda local si corresponde), promedio de las réplicas."),
    ("Iteraciones Promedio", "Iteraciones de ALNS que alcanzan a hacerse en la hora, promedio de las réplicas."),
    ("Réplicas", "Réplicas hechas de las previstas (semillas 1 a 10)."),
    ("Tiempo 2 fases (s)", "Hoja de réplicas: tiempo de la solución inicial (inserción aleatoria en la mejor "
                           "posición, Sección 4.1 del paper). El encabezado es el del Excel de Erdoğan, para unirlos."),
    ("Iteración del mejor", "Hoja de réplicas: iteración en que se encontró la mejor solución (0 = la inicial)."),
    ("Cortada por tiempo", "Hoja de réplicas: Sí si la réplica terminó por el límite de tiempo, que es el "
                           "criterio de parada (no hay tope de iteraciones)."),
    ("Evaluaciones", "Rutas evaluadas con el DP exacto (O(n²)) y con la regla heurística (O(n)), incluidas las "
                     "rutas parciales de los operadores de destrucción y reparación."),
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


def resumen_instancias(filas):
    """Por instancia: BKS, su origen y las medidas de cada algoritmo sobre sus réplicas."""
    grupos = {}
    for f in sorted(filas.values(), key=_orden):
        grupos.setdefault(f["instancia"], {"fila": f, "algoritmos": {}})["algoritmos"] \
            .setdefault(f["algoritmo"], []).append(f)
    resumen = []
    for g in grupos.values():
        mejores = {clave: min(r["costo"] for r in reps) for clave, reps in g["algoritmos"].items()}
        bks = min(mejores.values())
        origen = [ALGORITMOS[c]["corto"] for c, v in mejores.items() if abs(v - bks) <= 1e-6 * max(1.0, abs(bks))]
        medidas = {}
        for clave, reps in g["algoritmos"].items():
            costos = [r["costo"] for r in reps]
            por_iter = [r["segundos_por_iteracion"] for r in reps if r["segundos_por_iteracion"] is not None]
            prom = sum(costos) / len(costos)
            medidas[clave] = {
                "costo_prom": prom, "costo_mejor": mejores[clave],
                "gap_prom": (prom - bks) / bks, "gap_mejor": (mejores[clave] - bks) / bks,
                "t_prom": sum(r["segundos"] for r in reps) / len(reps),
                "t_iter": sum(por_iter) / len(por_iter) if por_iter else None,
                "iter_prom": sum(r["iteraciones"] for r in reps) / len(reps),
                "replicas": len(reps),
            }
        resumen.append({"fila": g["fila"], "bks": bks, "origen": ", ".join(origen), "medidas": medidas})
    return resumen


def hoja_resultados(ws, filas):
    ws.title = "Resultados"
    fijas = [("banco", "Banco", None, 10), ("instancia", "Instancia", None, 30), ("n", "N", None, 6),
             ("id", "ID", None, 6), ("h", "h", None, 9)]
    bloques = ([("Instancia", fijas), ("Mejor solución conocida", [("bks", "BKS", NUM, 12),
                                                                    ("origen", "Origen BKS", None, 30)])]
               + [(alg["titulo"], POR_ALGORITMO) for alg in ALGORITMOS.values()])
    col, inicios = 1, []
    for titulo, columnas in bloques:
        inicios.append(col)
        ws.merge_cells(start_row=1, start_column=col, end_row=1, end_column=col + len(columnas) - 1)
        _celda(ws, 1, col, titulo, BLANCA, relleno=AZUL, alineacion=CENTRO)
        for k, (_, texto, _, ancho) in enumerate(columnas):
            _celda(ws, 2, col + k, texto, NEGRITA, relleno=CELESTE, alineacion=CENTRO)
            ws.column_dimensions[get_column_letter(col + k)].width = ancho
        col += len(columnas)
    ws.row_dimensions[2].height = 40

    resumen = resumen_instancias(filas)
    for r, inst in enumerate(resumen, 3):
        for k, (clave, _, _, _) in enumerate(fijas, 1):
            _celda(ws, r, k, inst["fila"][clave])
        _celda(ws, r, inicios[1], inst["bks"], formato=NUM)
        _celda(ws, r, inicios[1] + 1, inst["origen"])
        for inicio, clave in zip(inicios[2:], ALGORITMOS):
            m = inst["medidas"].get(clave)
            if m is None:
                continue
            # En verde, los algoritmos que alcanzan el BKS con su mejor réplica
            relleno = VERDE if m["gap_mejor"] <= 1e-6 else None
            for k, (campo, _, formato, _) in enumerate(POR_ALGORITMO):
                _celda(ws, r, inicio + k, m[campo], formato=formato, relleno=relleno)
    for inicio in inicios[1:]:
        for r in range(1, len(resumen) + 3):
            ws.cell(r, inicio).border = SEPARADOR
    ws.freeze_panes = "F3"
    ws.auto_filter.ref = f"A2:{get_column_letter(col - 1)}{max(len(resumen) + 2, 3)}"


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
    _celda(ws, 1, 1, "TRPPD-H3 · ALNS de Hornstra et al. (2020) adaptado a Σ Dᵢ", TITULO)
    ns = sorted({f["n"] for f in filas.values()})
    motores = sorted({f["motor"] for f in filas.values()})
    parametros = [
        ("N", ", ".join(map(str, ns))),
        ("Instancias", "N ≤ 25 sin sufijo y N ≥ 30 del banco de Erdogan; ID 1 a 10; h = 0,1 / 0,5 / 1 con "
                       "N ≤ 60 y h = 20/N con N ≥ 80"),
        ("Réplicas", f"semillas {REPLICAS.start} a {REPLICAS.stop - 1} (la réplica r usa la semilla r)"),
        ("Parada", f"{LIMITE_TIEMPO} s por réplica" + (f" o {ITERACIONES_MAX} iteraciones" if ITERACIONES_MAX
                                                       else "; sin tope de iteraciones (el paper usa 25 000)")),
        ("Destrucción", f"{', '.join(n for n, _ in DESTRUCCION)}; q al azar entre {Q_MIN:.0%} y {Q_MAX:.0%} de "
                        f"los clientes; p = {ALEATORIEDAD}"),
        ("Reparación", ", ".join(n for n, _ in REPARACION)),
        ("Búsqueda local", f"{', '.join(n for n, _ in BUSQUEDA_LOCAL)}; al encontrar una nueva mejor solución y "
                           f"cada {REINICIO_PESOS} iteraciones (sobre la solución actual)"),
        ("Pesos", f"iniciales {PESO_INICIAL}; se suma σ = {SIGMA} (nueva mejor, mejora la actual, aceptada sin "
                  f"mejorar) al par de operadores usado; se reinician cada {REINICIO_PESOS} iteraciones"),
        ("Recocido simulado", f"T0 tal que una solución {PEOR_INICIAL:.0%} peor que la inicial se acepta con "
                              f"probabilidad {PROB_INICIAL}; baja de forma geométrica con el tiempo hasta "
                              f"{TEMPERATURA_FINAL:.1%} de T0"),
        ("Evaluación", "ALNS exacto: DP de Erdoğan et al. (O(n²)); ALNS heurístico: regla del umbral (O(n)) en los "
                       "operadores. En ambos, la solución de cada iteración y la final se evalúan con el DP exacto"),
        ("Motor", ", ".join(motores) or MOTOR),
        ("JSON", "alns/<algoritmo>/<instancia>.json: la mejor réplica de cada algoritmo"),
        ("Actualizado", datetime.now().replace(microsecond=0)),
    ]
    r = 3
    for nombre, valor in parametros:
        _celda(ws, r, 1, nombre, NEGRITA, alineacion=ARRIBA)
        _celda(ws, r, 2, valor, formato="yyyy-mm-dd hh:mm" if isinstance(valor, datetime) else None,
               alineacion=Alignment(horizontal="left", vertical="top", wrap_text=True))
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
    _celda(ws, r, 2, "Hoja Resultados: el algoritmo alcanza el BKS con su mejor réplica.", alineacion=ARRIBA)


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
    Si está abierto en Excel, avisa y se reintenta al terminar la siguiente réplica."""
    archivo.parent.mkdir(parents=True, exist_ok=True)
    with candado(archivo):
        filas = {**leer_excel(archivo), **filas}
        wb = Workbook()
        hoja_resultados(wb.active, filas)
        hoja_replicas(wb.create_sheet(HOJA_REPLICAS), filas)
        hoja_definiciones(wb.create_sheet("Definiciones"), filas)
        temporal = archivo.with_name(f"{archivo.stem}_tmp.xlsx")
        try:
            wb.save(temporal)
            os.replace(temporal, archivo)
        except PermissionError:
            print(f"  ! No se pudo escribir {archivo.name} (¿abierto en Excel?); "
                  f"se reintenta al terminar la siguiente réplica")
    return filas


# ------------------------------ Lote ------------------------------

def archivo_excel():
    return CARPETA_SALIDA / "heuristicas_alns.xlsx"


def correr(tamanos, algoritmos, replicas, ids):
    """Corre los algoritmos (primero el heurístico) sobre las instancias; False si se cortó."""
    excel = archivo_excel()
    sufijo = dict(TAMANOS)
    instancias = [inst for n in tamanos for inst in instancias_de(n, sufijo[n]) if inst["id"] in ids]
    if not instancias:
        raise FileNotFoundError(f"No hay instancias con N = {_texto_n(tamanos)} en {CARPETA_INSTANCIAS}")
    filas = leer_excel(excel) if REANUDAR else {}
    total = len(instancias) * len(algoritmos) * len(replicas)
    hechas = sum((inst["nombre"], a, r) in filas for inst in instancias for a in algoritmos for r in replicas)
    parada = f"{LIMITE_TIEMPO} s" + (f" o {ITERACIONES_MAX} iteraciones" if ITERACIONES_MAX else "")
    print(f"ALNS, N = {_texto_n(tamanos)}: {len(instancias)} instancias × {len(algoritmos)} algoritmos × "
          f"{len(replicas)} réplicas, {parada} por réplica, {MOTOR}")
    print(f"Excel: {excel}" + (f"  ({hechas} de {total} réplicas ya hechas)" if hechas else ""))

    k = hechas
    try:
        for clave in algoritmos:
            for inst in instancias:
                pendientes = [r for r in replicas if (inst["nombre"], clave, r) not in filas]
                if not pendientes:
                    continue
                print(f"\n=== {ALGORITMOS[clave]['corto']} | Banco {banco_de(inst['nombre'])} | N = {inst['n']} | "
                      f"h = {inst['h']:g} | ID = {inst['id']}   ({inst['nombre']})")
                for r in pendientes:
                    k += 1
                    print(f"  {datetime.now():%H:%M}  [{k}/{total}] réplica {r:<3} ",
                          end="\n" if MOSTRAR_MEJORAS else "", flush=True)
                    res = resolver(inst, clave, semilla=r)
                    print(f"Σ D = {res['objetivo']:<12.2f} {res['segundos']:10.2f} s  "
                          f"{res['iteraciones']} iteraciones")
                    archivo_json(clave, inst["nombre"]).parent.mkdir(parents=True, exist_ok=True)
                    with candado(archivo_json(clave, inst["nombre"])):
                        guardar_si_mejora(inst, res)
                    filas[inst["nombre"], clave, r] = fila_excel(inst, clave, r, res)
                    filas = guardar_excel(filas, excel)
    except KeyboardInterrupt:
        print("\nDetenido. El Excel tiene las réplicas terminadas; vuelve a ejecutar el script "
              "para seguir.")
        return False
    print(f"\nListo: {excel}")
    return True


# --------------------------- Argumentos ---------------------------

USO = f"""Uso: python lote_alns_trppdh3.py <N> [--alg a,b] [--replicas 1-10] [--id 1-10]

  <N>          all = N 5, 10, 15, 20, 25, 30, 40, 50, 60, 80, 100, ..., 200,
               o un valor (80), varios (80,100) o un rango (80-120)
  --alg        algoritmos, separados por comas: {', '.join(ALGORITMOS)} (por defecto, los dos)
  --replicas   réplicas (la réplica r usa la semilla r): 3, 1,5 o 1-10 (por defecto, 1-10)
  --id         instancias de e_vigo: 3, 1,4 o 1-10 (por defecto, 1-10)

Ejemplos:
  python lote_alns_trppdh3.py all
  python lote_alns_trppdh3.py 80
  python lote_alns_trppdh3.py 200 --alg alns_exacto --replicas 3-4 --id 1"""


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
    """(tamaños, algoritmos, réplicas, ids) a partir de los argumentos."""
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
    desconocidas = set(opciones) - {"--alg", "--replicas", "--id"}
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
    return tamanos, algoritmos, replicas, ids


def main():
    sys.stdout.reconfigure(line_buffering=True)   # avance visible aunque se redirija a un archivo
    try:
        tamanos, algoritmos, replicas, ids = leer_argumentos(sys.argv[1:])
    except ValueError as error:
        raise SystemExit(f"Error: {error}\n\n{USO}")
    try:
        completo = correr(tamanos, algoritmos, replicas, ids)
    except FileNotFoundError as error:
        raise SystemExit(f"Error: {error}")
    raise SystemExit(0 if completo else 1)


if __name__ == "__main__":
    main()
