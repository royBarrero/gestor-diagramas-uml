"""Schemas del endpoint de sugerencia de atributos con el modelo propio (CU14 en CU06)."""

from pydantic import BaseModel, Field


class SugerirAtributosIn(BaseModel):
    clase_id: str = Field(min_length=1, max_length=100)


class AtributoSugerido(BaseModel):
    nombre: str
    tipo: str


class SugerirAtributosOut(BaseModel):
    estado: str  # "ok"
    mensaje: str | None = None
    atributos: list[AtributoSugerido] = []
