"""Preprocesado del nombre de un atributo, compartido por el entrenamiento
(ml/tipos_dato/entrenar.py) y la predicción en la app (app/services/predictor_tipos.py).
Tiene que ser exactamente el mismo en los dos lados."""

import re

from app.services.constantes_diagrama import normalizar


def preprocesar(nombre: str) -> str:
    """'fechaNacimiento' -> 'fecha nacimiento', 'precio_total' -> 'precio total',
    'IVA' -> 'iva', 'añoFabricación' -> 'ano fabricacion'."""
    texto = re.sub(r"([a-záéíóúñ0-9])([A-ZÁÉÍÓÚÑ])", r"\1 \2", (nombre or "").strip())
    texto = re.sub(r"[^a-z0-9]+", " ", normalizar(texto))
    return texto.strip()
