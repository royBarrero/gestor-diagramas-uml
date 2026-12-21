import { useCallback, useState } from 'react'
import { api } from '../services/api'

// CU14 en CU06: pide atributos típicos para una clase al modelo que entrenamos
// (backend/ml/atributos_clase).
// No toca el diagrama: el inspector agrega los que el usuario elige.
export function useSugerirAtributos(diagramaId) {
  // inactivo | cargando | listo | error
  const [estado, setEstado] = useState('inactivo')
  const [mensaje, setMensaje] = useState(null)
  const [sugerencias, setSugerencias] = useState([])

  const pedir = useCallback(
    async (claseId) => {
      setEstado('cargando')
      setMensaje(null)
      setSugerencias([])
      try {
        const { data } = await api.post(`/diagramas/${diagramaId}/sugerir-atributos`, { clase_id: claseId })
        setSugerencias(data.atributos ?? [])
        setMensaje(data.mensaje ?? null)
        setEstado(data.estado === 'ok' ? 'listo' : 'error')
      } catch {
        setEstado('error')
        setMensaje('No se pudieron pedir sugerencias. Intentá de nuevo.')
      }
    },
    [diagramaId]
  )

  const quitar = useCallback((nombre) => {
    setSugerencias((actuales) => actuales.filter((s) => s.nombre !== nombre))
  }, [])

  return { estado, mensaje, sugerencias, pedir, quitar }
}
