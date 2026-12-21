"""Entrena el recomendador de atributos para una clase (IA local propia, usada
en CU06 por el botón "Sugerir atributos"). Desde backend/:

    venv\\Scripts\\python -m ml.atributos_clase.entrenar

Pasos:
1. Lee dataset.json (clases con sus atributos típicos, por dominio).
2. Separa un test con dominios completos que el modelo no ve (GroupShuffleSplit).
3. Elige k y el peso del contexto con validación cruzada por dominio (GroupKFold),
   solo sobre el entrenamiento.
4. Evalúa una sola vez en el test contra dos líneas base: "los atributos más
   comunes" y el mismo modelo sin contexto.
5. Reentrena con todos los datos y guarda modelo.joblib y metricas.json.

Cómo se evalúa una clase del test: se le pide al modelo 6 atributos para su
nombre (con el contexto de su dominio, como si fuera un diagrama nuevo) y se
cuentan cuántos están entre los atributos reales de esa clase en el dataset.
Es una medida exigente: un sinónimo ("correo" en vez de "email") cuenta como error.
"""

import json
from collections import Counter, defaultdict
from datetime import datetime
from itertools import product
from pathlib import Path

import joblib
import numpy as np
import sklearn
from sklearn.model_selection import GroupKFold, GroupShuffleSplit

from ml.atributos_clase.modelo import RecomendadorAtributos, texto_contexto
from ml.tipos_dato.preprocesado import preprocesar

CARPETA = Path(__file__).resolve().parent
SEMILLA = 42
CANTIDAD = 6
GRILLA = {
    "k": [3, 5, 8],
    "peso_contexto": [0.0, 0.3, 0.6],
    "peso_popularidad": [0.0, 0.5, 1.0, 2.0],
    "soporte_minimo": [1, 2],
}
# Nombres de control que no tienen nada que ver con ningún dominio del dataset:
# el umbral se elige para que ninguno reciba sugerencias.
FUERA_DE_DOMINIO = ["Dinosaurio", "Planeta", "Volcan", "Galaxia", "Unicornio", "Meteorito", "Dragon", "Cometa"]
MARGEN_UMBRAL = 0.05


def _consulta(clase: dict, clases_del_dominio: list[str]) -> tuple[str, str]:
    otras = [c for c in clases_del_dominio if c != clase["clase"]]
    return clase["clase"], texto_contexto(clase["dominio"].replace("_", " "), *otras)


def _evaluar(recomendar, clases: list[dict]) -> dict:
    """recomendar(clase, contexto) -> lista de nombres. Promedios sobre las clases."""
    por_dominio = defaultdict(list)
    for c in clases:
        por_dominio[c["dominio"]].append(c["clase"])
    precision, recall, al_menos_2, con_respuesta = [], [], [], []
    for c in clases:
        reales = {preprocesar(a["nombre"]) for a in c["atributos"]}
        sugeridos = [preprocesar(n) for n in recomendar(*_consulta(c, por_dominio[c["dominio"]]))]
        aciertos = len(reales & set(sugeridos))
        precision.append(aciertos / CANTIDAD)
        recall.append(aciertos / len(reales))
        al_menos_2.append(aciertos >= 2)
        con_respuesta.append(bool(sugeridos))
    return {
        "precision_at_6": round(float(np.mean(precision)), 3),
        "recall_at_6": round(float(np.mean(recall)), 3),
        "acierta_al_menos_2": round(float(np.mean(al_menos_2)), 3),
        "cobertura": round(float(np.mean(con_respuesta)), 3),
    }


def _umbral(clases) -> float:
    """Apenas por encima del parecido máximo que alcanza un nombre de control."""
    modelo = RecomendadorAtributos().fit(clases)
    return round(max(modelo.similitud_nombre(n) for n in FUERA_DE_DOMINIO) + MARGEN_UMBRAL, 2)


def _modelo(clases, umbral, k, peso_contexto, peso_popularidad, soporte_minimo):
    return RecomendadorAtributos(
        k=k,
        peso_contexto=peso_contexto,
        peso_popularidad=peso_popularidad,
        umbral_nombre=umbral,
        soporte_minimo=soporte_minimo,
    ).fit(clases)


def _usando(modelo):
    return lambda clase, contexto: [r["nombre"] for r in modelo.recomendar(clase, contexto, CANTIDAD)]


def main():
    clases = json.loads((CARPETA / "dataset.json").read_text(encoding="utf-8"))
    dominios = np.array([c["dominio"] for c in clases])
    corte = GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=SEMILLA)
    ind_train, ind_test = next(corte.split(clases, groups=dominios))
    train, test = [clases[i] for i in ind_train], [clases[i] for i in ind_test]
    dominios_test = sorted({str(d) for d in dominios[ind_test]})
    print(f"{len(clases)} clases, {len(set(dominios))} dominios. Test: {len(test)} clases de {dominios_test}\n")

    umbral = _umbral(train)
    print(f"Umbral de parecido del nombre (nombres de control + {MARGEN_UMBRAL}): {umbral}\n")

    # Validación cruzada por dominio sobre el entrenamiento para elegir los parámetros.
    validacion = GroupKFold(n_splits=5)
    grupos = dominios[ind_train]
    resultados_cv = {}
    for k, peso_ctx, peso_pop, soporte in product(*GRILLA.values()):
        notas = []
        for i_fit, i_val in validacion.split(train, groups=grupos):
            modelo = _modelo([train[i] for i in i_fit], umbral, k, peso_ctx, peso_pop, soporte)
            notas.append(_evaluar(_usando(modelo), [train[i] for i in i_val])["precision_at_6"])
        resultados_cv[(k, peso_ctx, peso_pop, soporte)] = round(float(np.mean(notas)), 3)
    for (k, peso_ctx, peso_pop, soporte), nota in sorted(resultados_cv.items(), key=lambda x: -x[1])[:5]:
        print(
            f"  validación cruzada  k={k} peso_contexto={peso_ctx} peso_popularidad={peso_pop} "
            f"soporte_minimo={soporte}  precision@6={nota}"
        )
    for soporte_ in GRILLA["soporte_minimo"]:
        mejor_ = max(v for c, v in resultados_cv.items() if c[3] == soporte_)
        print(f"  mejor con soporte_minimo={soporte_}: precision@6={mejor_}")
    k, peso_ctx, peso_pop, soporte = max(resultados_cv, key=resultados_cv.get)
    print(
        f"\nParámetros elegidos: k={k}, peso_contexto={peso_ctx}, peso_popularidad={peso_pop}, "
        f"soporte_minimo={soporte}\n"
    )

    # Evaluación final, una sola vez, en los dominios no vistos.
    modelo = _modelo(train, umbral, k, peso_ctx, peso_pop, soporte)
    sin_contexto = _modelo(train, umbral, k, 0.0, peso_pop, soporte)
    comunes = [n for n, _ in Counter(preprocesar(a["nombre"]) for c in train for a in c["atributos"]).most_common(CANTIDAD)]
    # Las clases del test que el modelo reconoce (a las que les sugiere algo).
    reconocidas = [c for c in test if modelo.recomendar(c["clase"], "", CANTIDAD)]
    resultados_test = {
        "linea_base_atributos_mas_comunes": _evaluar(lambda clase, contexto: comunes, test),
        "modelo_sin_contexto": _evaluar(_usando(sin_contexto), test),
        "modelo": _evaluar(_usando(modelo), test),
        "solo_clases_que_el_modelo_reconoce": {
            "cantidad": len(reconocidas),
            "linea_base_atributos_mas_comunes": _evaluar(lambda clase, contexto: comunes, reconocidas),
            "modelo": _evaluar(_usando(modelo), reconocidas),
        },
    }
    print("Test (dominios no vistos):")
    for nombre, valores in resultados_test.items():
        print(f"  {nombre:34} {valores}")

    umbral_final = _umbral(clases)
    final = _modelo(clases, umbral_final, k, peso_ctx, peso_pop, soporte)
    ejemplos = {}
    for clase, contexto in [
        ("Automovil", "concesionaria venta de autos usados Cliente Venta"),
        ("venta", "Sistema Libreria usuario producto proveedor"),
        ("Cliente", "banco Cuenta Transaccion"),
        ("Cliente", "tienda de ropa Producto Venta"),
        ("Docente", "colegio Estudiante Curso"),
        *[(nombre, "") for nombre in FUERA_DE_DOMINIO],
    ]:
        ejemplos[f"{clase} | {contexto}"] = [f"{r['nombre']}:{r['tipo']}" for r in final.recomendar(clase, contexto)]
    sin_sugerencias = [n for n in FUERA_DE_DOMINIO if not ejemplos[f"{n} | "]]
    print(f"\nClases fuera de dominio sin sugerencias: {len(sin_sugerencias)}/{len(FUERA_DE_DOMINIO)}")
    print("\nEjemplos con el modelo final:")
    for consulta, sugeridos in ejemplos.items():
        print(f"  {consulta:55} -> {', '.join(sugeridos) or '(sin sugerencias)'}")

    joblib.dump(final, CARPETA / "modelo.joblib")
    metricas = {
        "fecha_entrenamiento": datetime.now().isoformat(timespec="seconds"),
        "version_scikit_learn": sklearn.__version__,
        "clases": len(clases),
        "dominios": len(set(dominios)),
        "dominios_test": dominios_test,
        "validacion_cruzada_precision_at_6": {
            f"k={k_} peso_contexto={c} peso_popularidad={p} soporte_minimo={sm}": nota
            for (k_, c, p, sm), nota in resultados_cv.items()
        },
        "parametros": {
            "k": k,
            "peso_contexto": peso_ctx,
            "peso_popularidad": peso_pop,
            "soporte_minimo": soporte,
            "umbral_nombre": umbral_final,
        },
        "test": resultados_test,
        "fuera_de_dominio_sin_sugerencias": f"{len(sin_sugerencias)}/{len(FUERA_DE_DOMINIO)}",
        "ejemplos": ejemplos,
    }
    (CARPETA / "metricas.json").write_text(json.dumps(metricas, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\nGuardado modelo.joblib y metricas.json")


if __name__ == "__main__":
    main()
