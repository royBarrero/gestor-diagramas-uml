import { useCallback } from 'react'
import { api } from '../services/api'

// IA local propia (CU14 en CU06): el modelo entrenado en backend/ml/tipos_dato
// predice el tipo de dato de un atributo a partir de su nombre. Devuelve el
// tipo, o null si el modelo no está seguro o la consulta falla: en ese caso el
// atributo queda sin tipo, como antes.
export function usePredecirTipo() {
  return useCallback(async (nombre) => {
    try {
      const { data } = await api.post('/ia/predecir-tipos', { nombres: [nombre] })
      return data.predicciones?.[0]?.tipo ?? null
    } catch {
      return null
    }
  }, [])
}
