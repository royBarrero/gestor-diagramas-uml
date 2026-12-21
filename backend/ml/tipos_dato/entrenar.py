"""Entrena el modelo que predice el tipo de dato de un atributo a partir de su
nombre (IA local propia, usada en CU06). Desde backend/:

    venv\\Scripts\\python -m ml.tipos_dato.entrenar

Pasos:
1. Lee dataset.csv (nombre, tipo, dominio, fuente).
2. Separa un conjunto de test con dominios completos que el modelo no ve al
   entrenar (GroupShuffleSplit), para medir si generaliza a sistemas nuevos.
3. Compara con validación cruzada por dominio (GroupKFold) tres modelos sobre
   TF-IDF de n-gramas de caracteres: Naive Bayes, Regresión Logística y SVM lineal.
4. Evalúa el mejor una sola vez en el test, junto a dos líneas base.
5. Elige el umbral de confianza (debajo de él la app no pone tipo).
6. Reentrena el elegido con todos los datos y guarda modelo.joblib y metricas.json.
"""

import csv
import json
from datetime import datetime
from pathlib import Path

import joblib
import numpy as np
import sklearn
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.model_selection import GroupKFold, GroupShuffleSplit, cross_val_predict
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import make_pipeline
from sklearn.svm import LinearSVC

from ml.tipos_dato.preprocesado import preprocesar

CARPETA = Path(__file__).resolve().parent
SEMILLA = 42
# Debajo de esta precisión, preferimos no poner tipo a poner uno equivocado.
PRECISION_OBJETIVO = 0.95


def _vectorizador():
    return TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True)


MODELOS = {
    "naive_bayes": lambda: make_pipeline(_vectorizador(), MultinomialNB(alpha=0.1)),
    "regresion_logistica": lambda: make_pipeline(
        _vectorizador(), LogisticRegression(alpha=0.1, max_iter=2000, random_state=SEMILLA)
    ),
    "svm_lineal": lambda: make_pipeline(
        _vectorizador(), CalibratedClassifierCV(LinearSVC(C=1, random_state=SEMILLA), cv=3)
    ),
}


def regla_por_prefijo(texto: str) -> str:
    """Línea base: lo que haría alguien con un par de reglas a mano."""
    palabra = texto.split(" ")[0] if texto else ""
    if palabra in ("fecha", "hora"):
        return "Date"
    if palabra in ("es", "tiene", "esta"):
        return "boolean"
    if palabra in ("precio", "monto", "costo", "total", "saldo"):
        return "double"
    if palabra in ("cantidad", "numero", "id", "edad", "anio"):
        return "int"
    return "String"


def _metricas(reales, predichos, etiquetas) -> dict:
    return {
        "accuracy": round(accuracy_score(reales, predichos), 3),
        "f1_macro": round(f1_score(reales, predichos, labels=etiquetas, average="macro", zero_division=0), 3),
    }


def _elegir_umbral(reales, probabilidades, clases) -> float:
    """El umbral más bajo cuyas predicciones (las que superan el umbral) aciertan
    al menos PRECISION_OBJETIVO. Se calcula sobre predicciones de validación
    cruzada del entrenamiento, nunca sobre el test."""
    confianza = probabilidades.max(axis=1)
    predichos = clases[probabilidades.argmax(axis=1)]
    for umbral in np.arange(0.30, 0.96, 0.05):
        cubiertos = confianza >= umbral
        if cubiertos.any() and (predichos[cubiertos] == reales[cubiertos]).mean() >= PRECISION_OBJETIVO:
            return round(float(umbral), 2)
    return 0.95


def _cobertura(reales, probabilidades, clases, umbral) -> dict:
    confianza = probabilidades.max(axis=1)
    predichos = clases[probabilidades.argmax(axis=1)]
    cubiertos = confianza >= umbral
    return {
        "cobertura": round(float(cubiertos.mean()), 3),
        "precision_cubiertos": round(float((predichos[cubiertos] == reales[cubiertos]).mean()), 3),
    }


def main():
    with open(CARPETA / "dataset.csv", encoding="utf-8") as archivo:
        filas = list(csv.DictReader(archivo))
    nombres = np.array([f["nombre"] for f in filas])
    textos = np.array([preprocesar(n) for n in nombres])
    tipos = np.array([f["tipo"] for f in filas])
    dominios = np.array([f["dominio"] for f in filas])
    etiquetas = sorted(str(t) for t in set(tipos))

    corte = GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=SEMILLA)
    ind_train, ind_test = next(corte.split(textos, tipos, dominios))
    dominios_test = sorted(str(d) for d in set(dominios[ind_test]))
    print(f"{len(filas)} filas, {len(set(dominios))} dominios. Test: {len(ind_test)} filas de {dominios_test}\n")

    # Validación cruzada por dominio, solo con el entrenamiento, para elegir el modelo.
    validacion = GroupKFold(n_splits=5)
    resultados_cv = {}
    for nombre, crear in MODELOS.items():
        predichos = cross_val_predict(
            crear(), textos[ind_train], tipos[ind_train], groups=dominios[ind_train], cv=validacion
        )
        resultados_cv[nombre] = _metricas(tipos[ind_train], predichos, etiquetas)
        print(f"  validación cruzada  {nombre:20} {resultados_cv[nombre]}")
    elegido = max(resultados_cv, key=lambda m: resultados_cv[m]["f1_macro"])
    print(f"\nModelo elegido: {elegido}\n")

    # Umbral de confianza, con probabilidades de validación cruzada del entrenamiento.
    prob_cv = cross_val_predict(
        MODELOS[elegido](), textos[ind_train], tipos[ind_train], groups=dominios[ind_train],
        cv=validacion, method="predict_proba",
    )
    umbral = _elegir_umbral(tipos[ind_train], prob_cv, np.array(etiquetas))

    # Evaluación final, una sola vez, en los dominios que no vio.
    modelo = MODELOS[elegido]().fit(textos[ind_train], tipos[ind_train])
    pred_test = modelo.predict(textos[ind_test])
    prob_test = modelo.predict_proba(textos[ind_test])
    vistos_en_train = set(textos[ind_train])
    nuevos = np.array([t not in vistos_en_train for t in textos[ind_test]])

    test = {
        "linea_base_todo_string": _metricas(tipos[ind_test], ["String"] * len(ind_test), etiquetas),
        "linea_base_reglas_prefijo": _metricas(
            tipos[ind_test], [regla_por_prefijo(t) for t in textos[ind_test]], etiquetas
        ),
        "modelo": _metricas(tipos[ind_test], pred_test, etiquetas),
        "modelo_solo_nombres_nunca_vistos": {
            "cantidad": int(nuevos.sum()),
            **_metricas(tipos[ind_test][nuevos], pred_test[nuevos], etiquetas),
        },
        "con_umbral": {"umbral": umbral, **_cobertura(tipos[ind_test], prob_test, modelo.classes_, umbral)},
    }
    matriz = confusion_matrix(tipos[ind_test], pred_test, labels=etiquetas)
    errores = [
        f"{n} ({real} -> {pred})"
        for n, real, pred in zip(nombres[ind_test], tipos[ind_test], pred_test)
        if real != pred
    ]

    print("Test (dominios no vistos):")
    for clave in ("linea_base_todo_string", "linea_base_reglas_prefijo", "modelo", "modelo_solo_nombres_nunca_vistos"):
        print(f"  {clave:34} {test[clave]}")
    print(f"  {'con_umbral':34} {test['con_umbral']}")
    print("\nMatriz de confusión (filas = real, columnas = predicho):")
    print("  " + " ".join(f"{e:>8}" for e in etiquetas))
    for etiqueta, fila in zip(etiquetas, matriz):
        print(f"  {' '.join(f'{v:8}' for v in fila)}   {etiqueta}")
    print("\n" + classification_report(tipos[ind_test], pred_test, labels=etiquetas, zero_division=0))
    print("Errores en el test:", "; ".join(errores) or "ninguno")

    # Modelo final: el elegido, entrenado con todos los datos.
    final = MODELOS[elegido]().fit(textos, tipos)
    joblib.dump(final, CARPETA / "modelo.joblib")
    metricas = {
        "fecha_entrenamiento": datetime.now().isoformat(timespec="seconds"),
        "version_scikit_learn": sklearn.__version__,
        "filas": len(filas),
        "dominios": len(set(dominios)),
        "dominios_test": dominios_test,
        "etiquetas": etiquetas,
        "validacion_cruzada": resultados_cv,
        "modelo_elegido": elegido,
        "umbral_confianza": umbral,
        "test": test,
        "matriz_confusion": {"etiquetas": etiquetas, "valores": matriz.tolist()},
        "errores_test": errores,
    }
    (CARPETA / "metricas.json").write_text(json.dumps(metricas, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nGuardado modelo.joblib ({elegido}, umbral {umbral}) y metricas.json")


if __name__ == "__main__":
    main()
