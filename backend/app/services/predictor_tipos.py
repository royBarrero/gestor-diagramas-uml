"""IA local propia (CU14 dentro de CU06): predice el tipo de dato de un atributo
a partir de su nombre ("fechaNacimiento" -> Date). Usa el modelo que entrenamos
nosotros con ml/tipos_dato/entrenar.py (regresión logística sobre n-gramas de
caracteres); responde en milisegundos y no necesita Ollama ni internet.

Si el modelo no está seguro (confianza menor al umbral elegido al entrenar), no
devuelve tipo: el atributo queda como estaba. Si el archivo del modelo falta o
no carga, la app sigue funcionando igual, solo que sin predicción.
"""

import json
import logging
import threading
from pathlib import Path

from ml.tipos_dato.preprocesado import preprocesar

CARPETA_MODELO = Path(__file__).resolve().parent.parent.parent / "ml" / "tipos_dato"
UMBRAL_POR_DEFECTO = 0.75

logger = logging.getLogger(__name__)
_candado = threading.Lock()
_cargado = False
_modelo = None
_umbral = UMBRAL_POR_DEFECTO


def _cargar():
    """Carga modelo.joblib una sola vez (la primera vez que se pide una predicción)."""
    global _cargado, _modelo, _umbral
    with _candado:
        if _cargado:
            return
        _cargado = True
        try:
            import joblib

            _modelo = joblib.load(CARPETA_MODELO / "modelo.joblib")
            metricas = json.loads((CARPETA_MODELO / "metricas.json").read_text(encoding="utf-8"))
            _umbral = float(metricas.get("umbral_confianza", UMBRAL_POR_DEFECTO))
        except Exception:
            logger.exception("No se pudo cargar el modelo de tipos de dato; se sigue sin predicción")
            _modelo = None


def predecir_tipos(nombres: list[str]) -> list[dict]:
    """[{"nombre", "tipo" (o None si no está seguro), "confianza"}], en el mismo orden."""
    _cargar()
    textos = [preprocesar(n) for n in nombres]
    if _modelo is None:
        return [{"nombre": n, "tipo": None, "confianza": 0.0} for n in nombres]

    resultado = [{"nombre": n, "tipo": None, "confianza": 0.0} for n in nombres]
    indices = [i for i, t in enumerate(textos) if t]
    if indices:
        probabilidades = _modelo.predict_proba([textos[i] for i in indices])
        for i, fila in zip(indices, probabilidades):
            mejor = int(fila.argmax())
            confianza = round(float(fila[mejor]), 3)
            resultado[i]["confianza"] = confianza
            if confianza >= _umbral:
                resultado[i]["tipo"] = str(_modelo.classes_[mejor])
    return resultado
