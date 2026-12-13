"""ALNS exacto para el TRPPD-H3 (Hornstra, Silva, Roodbergen y Coelho, 2020, adaptado a Σ D_i).

    python ALNS_exacto.py 10                       # todas las instancias con n = 10, semilla 1
    python ALNS_exacto.py 30 --id 1-3 --semilla 2  # n = 30 (banco de Erdogan), instancias 1 a 3
    python ALNS_exacto.py vigo_n15_id2_h0.5 --tiempo 60
    python ALNS_exacto.py 10 --iter 25000 --tiempo 0   # 25 000 iteraciones, sin límite de tiempo

Adaptive Large Neighborhood Search (Algoritmo 1 de Hornstra et al.): en cada iteración un
operador de destrucción quita q clientes de la ruta y uno de reparación los vuelve a insertar;
los operadores se eligen por ruleta según su peso, que crece cuando dan buenos resultados. Si la
nueva solución es la mejor encontrada se le aplica una búsqueda local, y se acepta como solución
actual con el criterio de recocido simulado. Cada REINICIO_PESOS iteraciones los pesos vuelven a
su valor inicial y se aplica la búsqueda local a la solución actual.

"Exacto" (ALNS with DP policy, Tabla 6 del paper): todas las rutas se evalúan con el
Algoritmo 2.1 + DP de Erdoğan et al. (2012) adaptado a Σ D_i, que da las políticas óptimas.
ALNS_heuristico.py es el mismo algoritmo con la regla del umbral, O(n), en los operadores.

ADAPTACIÓN AL TRPPD-H3 (el paper resuelve el VRPSPD-H: varios vehículos, objetivo viaje +
manipulación):
  - Un solo vehículo y una sola ruta, con capacidad Q = max(Σα, Σβ). Una ruta parcial (con
    clientes en la bolsa) se evalúa con los clientes que tiene: su Σ D_i, su carga inicial Σα
    de esos clientes y la capacidad Q.
  - Objetivo Σ D_i (latencia): cada operación pesa por el número de clientes que retrasa, como en
    la adaptación de Erdoğan et al. de este proyecto (heuristicas_trppdh3.py).
  - Destrucción: aleatoria, peor, peor distancia, peor manipulación, relacionada y menor
    cantidad. "Route removal" y "cross route removal" necesitan dos o más rutas y no se usan.
    La "distancia" de una ruta es su viaje ponderado, Σ (clientes que espera)·c_ij, y su
    "manipulación" es el resto de Σ D_i.
  - Reparación: aleatoria, mejor inserción secuencial y mejor inserción perturbada (la y-ésima
    mejor posición, y al azar entre las 4 mejores, como en el paper: 0 a min(3, posiciones)).
  - Búsqueda local: reinserción, intercambio y 2-opt de la ruta; el "inter 3-opt" (mover un
    bloque de 2 o más clientes a otra ruta) queda como Or-opt (mover un bloque de 2 o 3 clientes
    a la mejor posición de la misma ruta). "Inter 2-opt" necesita dos rutas y no se usa.
  - Si un cliente no tiene ninguna posición factible (supera Q), se inserta donde la carga
    máxima es menor; la ruta resultante vale INF y no se acepta.
  - Costos: los operadores usan la evaluación del algoritmo (exacta o heurística); la solución
    que resulta de cada iteración se evalúa con el DP exacto, que es el costo que se compara
    para aceptarla, para la mejor solución y el que se informa (como en las variantes
    heurísticas de Erdoğan de este proyecto).
  - Parada: el paper usa 25 000 iteraciones; aquí, por defecto, LIMITE_TIEMPO segundos por
    réplica (ITERACIONES_MAX = None). La temperatura baja de forma geométrica según el tiempo
    transcurrido (o según las iteraciones si se fija ITERACIONES_MAX; con los dos topes, según el
    que esté más cerca de cumplirse), de T0 a 0,2 % de T0.
  - Parámetros de la Sección 6.1 del paper: q al azar entre 10 % y 35 % de n, p = 3, pesos
    iniciales 100, σ = (11, 3, 4) sumados al peso del par de operadores usado, reinicio de pesos
    cada 100 iteraciones, T0 tal que una solución 5 % peor que la inicial se acepta con
    probabilidad 0,5.
  - Azar con semilla (mulberry32, el mismo generador del proyecto): con ITERACIONES_MAX fijo y
    sin límite de tiempo, la misma semilla da la misma ruta.

Guarda cada solución en notebooks/alns/<algoritmo>/<instancia>.json (formato trppdh3-salida/1).
"""

import json
import math
import platform
import re
import sys
import time
from datetime import datetime
from pathlib import Path

try:
    import numpy as np
except ImportError:   # sin NumPy se usa el DP en Python puro (mismos resultados, más lento)
    np = None

CLAVE = "alns_exacto"
NOMBRE = "ALNS exacto · Hornstra et al. (2020)"
EVALUACION = "exacta"

LIMITE_TIEMPO = 3600     # segundos por réplica; None = sin límite
ITERACIONES_MAX = None   # tope de iteraciones (25 000 en el paper); None = sin tope

CARPETA_SCRIPT = Path(__file__).resolve().parent
CARPETA_INSTANCIAS = next((c / "Instancias" for c in (CARPETA_SCRIPT, CARPETA_SCRIPT.parent)
                           if (c / "Instancias").is_dir()), CARPETA_SCRIPT / "Instancias")
CARPETA_SALIDA = CARPETA_SCRIPT / "alns"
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


# ------------------------- Línea de comandos -------------------------

def _acepta(spec, valor):
    """"all", "10", "10,15" o "10-25"."""
    if spec == "all":
        return True
    for parte in spec.split(","):
        a, _, b = parte.partition("-")
        if (b and float(a) <= valor <= float(b)) or (not b and valor == float(a)):
            return True
    return False


def leer_instancias(spec, ids="all"):
    """Instancias de Instancias/ con n en spec (o un nombre "vigo_..."). Con n ≤ 25, las sin
    sufijo; con n ≥ 30, las del banco de Erdogan (como en el resto del proyecto)."""
    if spec.startswith("vigo_"):
        archivo = CARPETA_INSTANCIAS / f"{spec.removesuffix('.json')}.json"
        return [json.loads(archivo.read_text(encoding="utf-8"))]
    instancias = []
    for archivo in sorted(CARPETA_INSTANCIAS.glob("vigo_*.json")):
        m = re.fullmatch(r"vigo_n(\d+)_id(\d+)_h[\d.]+(_\w+)?\.json", archivo.name)
        if not m:
            continue
        n, id_, sufijo = int(m.group(1)), int(m.group(2)), m.group(3)
        if not _acepta(spec, n) or not _acepta(ids, id_):
            continue
        if (n <= 25 and sufijo) or (n >= 30 and sufijo != "_Erdogan"):
            continue
        instancias.append(json.loads(archivo.read_text(encoding="utf-8")))
    instancias.sort(key=lambda i: (i["n"], i["id"], i["h"]))
    return instancias


def guardar_salida(instancia, clave, nombre, res):
    """Escribe alns/<algoritmo>/<instancia>.json (formato trppdh3-salida/1)."""
    salida = {
        "formato": FORMATO,
        "generado": datetime.now().isoformat(timespec="seconds"),
        "algoritmo": {"clave": clave, "nombre": nombre,
                      "parametros": {"familia": "hornstra", **res["parametros"], "motor": MOTOR}},
        "instancia": instancia,
        "solucion": {
            "ruta": res["ruta"], "politica": res["politica"], "estado": "HEURISTICA",
            "objetivo": round(res["objetivo"], 6), "inicial": round(res["inicial"], 6),
            "segundos": round(res["segundos"], 6), "segundos_inicial": round(res["segundos_inicial"], 6),
            "segundos_total": round(res["segundos"], 6), "segundos_busqueda": round(res["segundos_busqueda"], 6),
            "iteraciones": res["iteraciones"], "iteracion_mejor": res["iteracion_mejor"],
            "segundos_mejor": round(res["segundos_mejor"], 6), "tiempo_agotado": res["tiempo_agotado"],
            "mejoras": [[it, round(t, 6), round(z, 6)] for it, t, z in res["mejoras"]],
            "evaluaciones": res["evaluaciones"], "operadores": res["operadores"],
        },
    }
    archivo = CARPETA_SALIDA / clave / f"{instancia['nombre']}.json"
    archivo.parent.mkdir(parents=True, exist_ok=True)
    archivo.write_text(json.dumps(salida, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return archivo


def ejecutar(clave, nombre, evaluacion, argumentos=None):
    """<n | 10,15 | 10-25 | all | vigo_...> [--id 1-3] [--semilla 1] [--tiempo 3600] [--iter 25000]
    [--no-guardar]. --tiempo 0 = sin límite."""
    args = list(sys.argv[1:] if argumentos is None else argumentos)
    spec, ids, semilla, limite, tope, guardar = None, "all", 1, LIMITE_TIEMPO, ITERACIONES_MAX, True
    k = 0
    while k < len(args):
        a = args[k]
        if a == "--id":
            ids = args[k + 1]
            k += 1
        elif a == "--semilla":
            semilla = int(args[k + 1])
            k += 1
        elif a == "--tiempo":
            limite = float(args[k + 1]) or None
            k += 1
        elif a == "--iter":
            tope = int(args[k + 1])
            k += 1
        elif a == "--no-guardar":
            guardar = False
        else:
            spec = a
        k += 1
    if spec is None:
        sys.exit(f"Uso: python {Path(sys.argv[0]).name} <n | 10,15 | 10-25 | all | vigo_...> [--id 1-3] "
                 f"[--semilla 1] [--tiempo {LIMITE_TIEMPO}] [--iter 25000] [--no-guardar]")
    instancias = leer_instancias(spec, ids)
    if not instancias:
        sys.exit(f"No hay instancias con n = {spec} en {CARPETA_INSTANCIAS}")
    print(f"{nombre}: {len(instancias)} instancias, semilla {semilla}, "
          f"límite {limite or 'sin límite'} s, tope {tope or 'sin tope'} de iteraciones, {MOTOR}")
    for inst in instancias:
        res = alns(inst, evaluacion, semilla, limite, tope)
        if guardar:
            guardar_salida(inst, clave, nombre, res)
        print(f"{inst['nombre']:<28} Σ D = {res['objetivo']:12.2f}  (inicial {res['inicial']:.2f})  "
              f"{res['segundos']:9.2f} s  {res['iteraciones']} iteraciones", flush=True)


if __name__ == "__main__":
    ejecutar(CLAVE, NOMBRE, EVALUACION)
