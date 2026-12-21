"""Recomendador de atributos por vecinos más cercanos (k-NN).

Para una clase nueva busca, en el dataset, las k clases más parecidas y propone
los atributos que esas clases tienen, puntuados por cuánto se parecen:

    parecido = similitud(nombre de la clase) + peso_contexto * similitud(contexto)

- El nombre se compara con TF-IDF de n-gramas de caracteres, así "Automovil"
  se parece a "Automoviles" o a "AutomovilUsado". Se usan n-gramas de 4 a 6
  letras (elegido por validación cruzada): con más cortos, nombres sin relación
  como "Cometa" y "Comentario" se parecen demasiado.
- El contexto es el dominio: del lado del dataset, el nombre del dominio y las
  clases que lo forman; del lado de la consulta, el nombre y la descripción del
  proyecto y las otras clases del diagrama. Sirve para que "Cliente" en un banco
  reciba atributos de banco y no de tienda.
- A cada atributo se le suma además peso_popularidad * (en qué fracción de las
  clases del dataset aparece): si los vecinos aportan pocos atributos, los
  lugares libres se completan con los más habituales (nombre, descripcion...).
- Consenso (soporte_minimo): un atributo solo se sugiere si lo tienen al menos
  ese número de vecinos. Así "venta" en una librería no recibe "comision", que
  solo tiene la Venta de la concesionaria. El respaldo por popularidad no
  devuelve lo que el consenso descartó.
- Si ningún nombre se parece lo suficiente (umbral), no se sugiere nada.

La clase se guarda con joblib desde ml/atributos_clase/entrenar.py y la carga
app/services/sugerencia_atributos.py.
"""

from collections import Counter, defaultdict

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from ml.tipos_dato.preprocesado import preprocesar


def texto_contexto(*partes: str) -> str:
    return " ".join(preprocesar(p) for p in partes if p)


class RecomendadorAtributos:
    def __init__(
        self,
        k: int = 5,
        peso_contexto: float = 0.3,
        peso_popularidad: float = 0.0,
        umbral_nombre: float = 0.3,
        soporte_minimo: int = 1,
    ):
        self.k = k
        self.peso_contexto = peso_contexto
        self.peso_popularidad = peso_popularidad
        self.umbral_nombre = umbral_nombre
        self.soporte_minimo = soporte_minimo

    def fit(self, clases: list[dict]):
        """clases: [{"dominio", "clase", "atributos": [{"nombre", "tipo"}]}]."""
        clases_por_dominio = defaultdict(list)
        for c in clases:
            clases_por_dominio[c["dominio"]].append(c["clase"])
        self.atributos_ = [[a["nombre"] for a in c["atributos"]] for c in clases]

        self.vector_nombre_ = TfidfVectorizer(analyzer="char_wb", ngram_range=(4, 6), sublinear_tf=True)
        self.matriz_nombre_ = self.vector_nombre_.fit_transform([preprocesar(c["clase"]) for c in clases])
        self.vector_contexto_ = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
        self.matriz_contexto_ = self.vector_contexto_.fit_transform(
            [texto_contexto(c["dominio"].replace("_", " "), *clases_por_dominio[c["dominio"]]) for c in clases]
        )

        # Tipo más frecuente de cada atributo en el dataset (ignora los sin tipo),
        # en qué fracción de las clases aparece y cómo se escribe más seguido.
        tipos, apariciones, escrituras = defaultdict(Counter), Counter(), defaultdict(Counter)
        for c in clases:
            for a in c["atributos"]:
                clave = preprocesar(a["nombre"])
                apariciones[clave] += 1
                escrituras[clave][a["nombre"]] += 1
                if a.get("tipo"):
                    tipos[clave][a["tipo"]] += 1
        self.tipos_ = {clave: contador.most_common(1)[0][0] for clave, contador in tipos.items()}
        self.popularidad_ = {clave: n / len(clases) for clave, n in apariciones.items()}
        self.escritura_ = {clave: contador.most_common(1)[0][0] for clave, contador in escrituras.items()}
        return self

    def similitud_nombre(self, clase: str) -> float:
        """Cuánto se parece el nombre a la clase más parecida del dataset (0 a 1)."""
        sim = cosine_similarity(self.vector_nombre_.transform([preprocesar(clase)]), self.matriz_nombre_)[0]
        return float(sim.max(initial=0))

    def recomendar(self, clase: str, contexto: str = "", cantidad: int = 6) -> list[dict]:
        """[{"nombre", "tipo" (o None), "puntaje"}], de mayor a menor puntaje."""
        sim_nombre = cosine_similarity(self.vector_nombre_.transform([preprocesar(clase)]), self.matriz_nombre_)[0]
        if sim_nombre.max(initial=0) < self.umbral_nombre:
            return []
        sim_contexto = (
            cosine_similarity(self.vector_contexto_.transform([contexto]), self.matriz_contexto_)[0]
            if contexto
            else np.zeros_like(sim_nombre)
        )
        parecido = np.where(sim_nombre >= self.umbral_nombre, sim_nombre + self.peso_contexto * sim_contexto, 0)
        vecinos = [i for i in np.argsort(-parecido)[: self.k] if parecido[i] > 0]

        puntaje, soporte = defaultdict(float), Counter()
        for i in vecinos:
            for nombre in self.atributos_[i]:
                clave = preprocesar(nombre)
                puntaje[clave] += float(parecido[i])
                soporte[clave] += 1
        # Consenso: un atributo que trae un solo vecino es propio de ese negocio
        # ("comision" de la Venta de una concesionaria) y no se sugiere. Si hay
        # un único vecino, se le cree a ese.
        minimo = min(self.soporte_minimo, len(vecinos))
        for clave in [c for c, n in soporte.items() if n < minimo]:
            del puntaje[clave]
        if self.peso_popularidad:
            for clave, fraccion in self.popularidad_.items():
                if clave in puntaje or clave not in soporte:
                    puntaje[clave] += self.peso_popularidad * fraccion
        mejores = sorted(puntaje, key=lambda c: (-puntaje[c], c))[:cantidad]
        return [
            {"nombre": self.escritura_[c], "tipo": self.tipos_.get(c), "puntaje": round(puntaje[c], 3)}
            for c in mejores
        ]
