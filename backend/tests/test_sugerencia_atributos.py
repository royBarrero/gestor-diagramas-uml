"""IA local propia: sugerencia de atributos para una clase (ml/atributos_clase)."""

import os
import re
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("DATABASE_URL", "postgresql://sin-conexion/pruebas")

from app.services import sugerencia_atributos as servicio
from app.services.constantes_diagrama import TIPOS_DATO


def _clase(id_, nombre, atributos=()):
    return {
        "id": id_,
        "type": "clase",
        "position": {"x": 0, "y": 0},
        "data": {
            "nombre": nombre,
            "metodos": [],
            "atributos": [
                {"id": f"{id_}-{i}", "texto": a, "tipo": "", "visibilidad": "publico"} for i, a in enumerate(atributos)
            ],
        },
    }


def _reiniciar():
    servicio._cargado = False
    servicio._modelo = None


class SugerenciaAtributosTest(unittest.TestCase):
    def setUp(self):
        _reiniciar()

    def tearDown(self):
        _reiniciar()

    def test_automovil_recibe_atributos_tipicos_con_tipo(self):
        contenido = {"nodes": [_clase("a", "Automovil"), _clase("c", "Cliente")], "edges": []}
        reconocida, atributos = servicio.sugerir_atributos("Concesionaria", "Venta de autos", "a", contenido)
        nombres = [a["nombre"] for a in atributos]
        self.assertTrue(reconocida)
        self.assertLessEqual(len(atributos), servicio.MAX_SUGERENCIAS)
        self.assertTrue({"marca", "modelo", "placa"} <= set(nombres), nombres)
        self.assertTrue(all(a["tipo"] in TIPOS_DATO for a in atributos))

    def test_no_repite_ni_sugiere_identificadores_ni_otras_clases(self):
        contenido = {
            "nodes": [_clase("l", "Libro", ["Titulo", "isbn"]), _clase("au", "Autor"), _clase("ca", "Categoria")],
            "edges": [],
        }
        _, atributos = servicio.sugerir_atributos("Biblioteca", None, "l", contenido)
        nombres = {a["nombre"] for a in atributos}
        self.assertTrue(atributos)
        self.assertFalse({n.lower() for n in nombres} & {"titulo", "isbn", "autor", "categoria"}, nombres)
        # "idioma" sí vale; "id", "idLibro" o "id_autor" no.
        self.assertFalse([n for n in nombres if re.fullmatch(r"id([A-Z_].*)?", n)], nombres)

    def test_clase_que_no_se_parece_a_ninguna(self):
        contenido = {"nodes": [_clase("d", "Dinosaurio")], "edges": []}
        self.assertEqual(servicio.sugerir_atributos("Parque", None, "d", contenido), (False, []))

    def test_clase_inexistente(self):
        with self.assertRaises(servicio.ClaseNoEncontradaError):
            servicio.sugerir_atributos("X", None, "no-existe", {"nodes": [_clase("a", "Automovil")]})

    def test_sin_archivo_del_modelo_sigue_funcionando(self):
        contenido = {"nodes": [_clase("a", "Automovil")], "edges": []}
        with patch.object(servicio, "CARPETA_MODELO", Path("no-existe")), self.assertLogs(servicio.logger, "ERROR"):
            self.assertEqual(servicio.sugerir_atributos("X", None, "a", contenido), (False, []))

    def test_camel_case(self):
        self.assertEqual(servicio.a_camel_case("fecha_publicacion"), "fechaPublicacion")
        self.assertEqual(servicio.a_camel_case("añoFabricación"), "anioFabricacion")
        self.assertEqual(servicio.a_camel_case("123"), "")


if __name__ == "__main__":
    unittest.main()
