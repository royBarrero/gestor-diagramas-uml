"""Schemas del endpoint de predicción de tipos de dato (IA local propia)."""

from typing import Annotated

from pydantic import BaseModel, Field

NombreAtributo = Annotated[str, Field(max_length=100)]


class PredecirTiposIn(BaseModel):
    nombres: list[NombreAtributo] = Field(min_length=1, max_length=50)


class TipoPredicho(BaseModel):
    nombre: str
    tipo: str | None
    confianza: float


class PredecirTiposOut(BaseModel):
    predicciones: list[TipoPredicho]
