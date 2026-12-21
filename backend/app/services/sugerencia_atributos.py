"""IA local propia (CU14 dentro de CU06): sugiere atributos típicos para una
clase, que el usuario agrega con un clic desde el editor. Usa el recomendador que
entrenamos con ml/atributos_clase/entrenar.py (vecinos más cercanos sobre un
dataset de clases y sus atributos); responde en milisegundos, sin internet.

Solo devuelve sugerencias: no modifica el diagrama. Si la clase no se parece a
ninguna del dataset (por ejemplo "Dinosaurio"), no sugiere nada.
"""

import logging
import re
import threading
import unicodedata
from pathlib import Path

from app.services.constantes_diagrama import TIPOS_DATO, normalizar
from app.services.predictor_tipos import predecir_tipos
from ml.atributos_clase.modelo import texto_contexto

CARPETA_MODELO = Path(__file__).resolve().parent.parent.parent / "ml" / "atributos_clase"
MAX_SUGERENCIAS = 6
# Se piden más de las que se muestran porque algunas se descartan al limpiar.
CANDIDATOS = 15
# El contenido del diagrama lo manda el cliente: se acota lo que se procesa.
MAX_LARGO_NOMBRE = 100
MAX_NOMBRES = 100

logger = logging.getLogger(__name__)
_candado = threading.Lock()
_cargado = False
_modelo = None


class ClaseNoEncontradaError(Exception):
    pass


def _cargar():
    """Carga modelo.joblib una sola vez (la primera vez que se pide una sugerencia)."""
    global _cargado, _modelo
    with _candado:
        if _cargado:
            return
        _cargado = True
        try:
            import joblib

            _modelo = joblib.load(CARPETA_MODELO / "modelo.joblib")
        except Exception:
            logger.exception("No se pudo cargar el recomendador de atributos; se sigue sin sugerencias")
            _modelo = None


def _texto(valor) -> str:
    return str(valor or "").strip()[:MAX_LARGO_NOMBRE]


def a_camel_case(nombre: str) -> str:
    """'fecha_publicacion' -> 'fechaPublicacion', 'añoFabricacion' -> 'anioFabricacion'.
    Vacío si no queda un identificador válido."""
    nombre = nombre.replace("ñ", "ni").replace("Ñ", "Ni")
    nombre = "".join(c for c in unicodedata.normalize("NFKD", nombre) if not unicodedata.combining(c))
    partes = [p for p in re.split(r"[^A-Za-z0-9]+", nombre) if p]
    if not partes:
        return ""
    camel = partes[0][0].lower() + partes[0][1:] + "".join(p[0].upper() + p[1:] for p in partes[1:])
    return camel if camel[0].isalpha() else ""


def _es_identificador(nombre: str, otras_clases: set[str]) -> bool:
    """id, idLibro, categoria_id, o el nombre de otra clase (autor cuando existe
    Autor): en el diagrama eso es la clave o una relación, no un atributo."""
    if re.fullmatch(r"id([A-Z_].*)?", nombre):
        return True
    clave = normalizar(nombre).replace("_", "")
    return any(clave in (otra, f"id{otra}", f"{otra}id") for otra in otras_clases)


def sugerir_atributos(
    proyecto_nombre: str, proyecto_descripcion: str | None, clase_id: str, contenido: dict
) -> tuple[bool, list[dict]]:
    """Devuelve (reconocida, [{"nombre", "tipo"}]): reconocida es False si la clase
    no se parece a ninguna del dataset. Lanza ClaseNoEncontradaError si la clase
    no está en el diagrama."""
    nodes = [n for n in (contenido or {}).get("nodes") or [] if isinstance(n, dict)]
    nodo = next((n for n in nodes if n.get("id") == clase_id), None)
    if nodo is None:
        raise ClaseNoEncontradaError(clase_id)

    data = nodo.get("data") or {}
    clase = _texto(data.get("nombre"))
    atributos = data.get("atributos") if isinstance(data.get("atributos"), list) else []
    existentes = {normalizar(_texto(a.get("texto"))) for a in atributos if isinstance(a, dict)}
    otras = [
        nombre
        for n in nodes[:MAX_NOMBRES]
        if n.get("id") != clase_id and (nombre := _texto((n.get("data") or {}).get("nombre")))
    ]

    _cargar()
    if _modelo is None or not clase:
        return False, []
    contexto = texto_contexto(_texto(proyecto_nombre), _texto(proyecto_descripcion), *otras)
    candidatos = _modelo.recomendar(clase, contexto, CANDIDATOS)
    if not candidatos:
        return False, []

    otras_clases = {normalizar(o).replace("_", "") for o in otras}
    limpios, vistos = [], set(existentes)
    for item in candidatos:
        nombre = a_camel_case(item["nombre"])
        clave = normalizar(nombre)
        if not nombre or clave in vistos or _es_identificador(nombre, otras_clases):
            continue
        vistos.add(clave)
        limpios.append({"nombre": nombre, "tipo": item["tipo"] if item["tipo"] in TIPOS_DATO else None})
        if len(limpios) == MAX_SUGERENCIAS:
            break

    # Los que no tienen tipo en el dataset lo toman del predictor de tipos.
    sin_tipo = [s for s in limpios if s["tipo"] is None]
    if sin_tipo:
        for sugerencia, prediccion in zip(sin_tipo, predecir_tipos([s["nombre"] for s in sin_tipo])):
            sugerencia["tipo"] = prediccion["tipo"] or "String"
    return True, limpios
