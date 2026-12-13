# Metaheurísticas con parada en 600 s o 1000 iteraciones

Corrida de las 6 metaheurísticas con el mismo criterio de parada: **600 s o 1000 iteraciones por
réplica, lo que pase primero** (Python 3.12.3 + NumPy 2.2.1, 10 réplicas con semillas 1 a 10,
del 2026-12-08 23:49 al 2026-12-12 09:33). Se guarda aparte para no mezclarla con los resultados
anteriores (heurísticas de Erdoğan sin límite con n ≤ 60 o con 1 h por réplica con n ≥ 80, y ALNS
con 1 h por réplica), que siguen en `erdogan/`, `alns/` y `resumenes/`.

```
metaheuristicas_600s_1000it/
  ils_exacto/ ils_heuristico/       ILS de Erdoğan et al. (2012), Algoritmo 4.2
  its_exacto/ its_heuristico/       ITS de Erdoğan et al. (2012), Algoritmo 4.3
  alns_exacto/ alns_heuristico/     ALNS de Hornstra et al. (2020), Algoritmo 1
  metaheuristicas_600s_1000it.xlsx  Excel original de la corrida, sin cambios (BKS solo entre
                                    estas 6 metaheurísticas)
  Resultados_G_MH.xlsx              mismo libro que resumenes/gurobi_resultados.xlsx, con estas
                                    metaheurísticas en lugar de las anteriores
```

Cada JSON (`<algoritmo>/<instancia>.json`, formato `trppdh3-salida/1`) es la mejor réplica de esa
metaheurística en la instancia. Instancias: Battarra con n = 5 a 25 y Erdogan con n = 30 a 200
(ID 1 a 10; h = 0,1 / 0,5 / 1 con n ≤ 60 y h = 20/n con n ≥ 80): 340 en total. Faltan algunas
réplicas (la hoja Definiciones de `Resultados_G_MH.xlsx` dice cuáles); `ils_heuristico/` traía
además un `vigo_n30_id4_h1_Erdogan.json.lock` de una réplica a medio escribir, que no se copió.

## Resultados_G_MH.xlsx

```bash
cd notebooks
python excel_resultados_g_mh.py   # reescribe Outputs/metaheuristicas_600s_1000it/Resultados_G_MH.xlsx
```

Tiene las mismas hojas, columnas y fórmulas que `gurobi_resultados.xlsx` (lo arma con las funciones
de `excel_resultados_trppdh3.py`):

- **Gurobi**: las mismas 1080 corridas (`Outputs/gurobi/`).
- **ILS, ITS y ALNS** (exacto y heurístico): las réplicas de `metaheuristicas_600s_1000it.xlsx`.
- **Heurística de 2 fases**: las réplicas de los resultados anteriores. Es determinista (su costo
  no depende de la corrida) y es la solución inicial de ILS e ITS; sus tiempos son de esa corrida.
- **BKS**: el menor Σ Dᵢ entre Gurobi, 2 fases y estas 6 metaheurísticas. No usa las réplicas
  anteriores: en 272 de las 340 instancias coincide con el de `gurobi_resultados.xlsx`, en 31 es
  menor (esta corrida encontró una solución mejor) y en 37 es mayor.

17 JSON se guardaron después de armar el Excel de la corrida (réplicas que terminaron más tarde) y
no coinciden con sus réplicas: 12 son de instancias sin esas réplicas en el Excel y 5 traen un
costo menor. La lista está en la hoja Definiciones; el Excel usa las réplicas y la página muestra
el JSON.
