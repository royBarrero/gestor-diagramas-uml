"""Router de la IA local propia (CU14, usada en CU06): predicción del tipo de dato
de un atributo con el modelo entrenado en ml/tipos_dato. No depende de un
diagrama: solo recibe nombres de atributos."""

from fastapi import APIRouter, Depends

from app.core.deps import get_current_user
from app.models.usuario import Usuario
from app.schemas.ia_local import PredecirTiposIn, PredecirTiposOut
from app.services.predictor_tipos import predecir_tipos

router = APIRouter(prefix="/ia", tags=["ia-local"])


@router.post("/predecir-tipos", response_model=PredecirTiposOut)
def predecir_tipos_endpoint(datos: PredecirTiposIn, usuario_actual: Usuario = Depends(get_current_user)):
    # `def` (no async): FastAPI lo corre en un hilo aparte y no frena el resto.
    return PredecirTiposOut(predicciones=predecir_tipos(datos.nombres))
