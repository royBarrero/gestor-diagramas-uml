"""IA local propia: predicción del tipo de dato de un atributo (ml/tipos_dato)."""

import os
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("DATABASE_URL", "postgresql://sin-conexion/pruebas")

from app.services import predictor_tipos
from ml.tipos_dato.preprocesado import preprocesar


def _reiniciar():
    predictor_tipos._cargado = False
    predictor_tipos._modelo = None
    predictor_tipos._umbral = predictor_tipos.UMBRAL_POR_DEFECTO


class PreprocesadoTest(unittest.TestCase):
    def test_separa_camel_case_y_normaliza(self):
        self.assertEqual(preprocesar("fechaNacimiento"), "fecha nacimiento")
        self.assertEqual(preprocesar("precio_total"), "precio total")
        self.assertEqual(preprocesar("añoFabricación"), "ano fabricacion")
        self.assertEqual(preprocesar("IVA"), "iva")
        self.assertEqual(preprocesar("  "), "")


class PredictorTiposTest(unittest.TestCase):
    def setUp(self):
        _reiniciar()

    def tearDown(self):
        _reiniciar()

    def test_predice_casos_claros(self):
        nombres = ["fechaRegistro", "esActivo", "precioTotal", "cantidadProductos", "direccion"]
        resultado = predictor_tipos.predecir_tipos(nombres)
        self.assertEqual([r["nombre"] for r in resultado], nombres)
        self.assertEqual([r["tipo"] for r in resultado], ["Date", "boolean", "double", "int", "String"])

    def test_si_no_esta_seguro_no_pone_tipo(self):
        resultado = predictor_tipos.predecir_tipos(["xq", ""])
        self.assertIsNone(resultado[0]["tipo"])
        self.assertLess(resultado[0]["confianza"], predictor_tipos._umbral)
        self.assertEqual(resultado[1], {"nombre": "", "tipo": None, "confianza": 0.0})

    def test_sin_archivo_del_modelo_sigue_funcionando(self):
        with patch.object(predictor_tipos, "CARPETA_MODELO", Path("no-existe")), self.assertLogs(
            predictor_tipos.logger, "ERROR"
        ):
            resultado = predictor_tipos.predecir_tipos(["fechaRegistro"])
        self.assertEqual(resultado, [{"nombre": "fechaRegistro", "tipo": None, "confianza": 0.0}])


if __name__ == "__main__":
    unittest.main()
