"""Pruebas del nucleo: deteccion, entorno y helpers. Sin modelos ni red."""

import os
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import backends  # noqa: E402
import config  # noqa: E402
import entorno  # noqa: E402
import server  # noqa: E402


class EntornoTest(unittest.TestCase):
    def test_modelos_dentro_del_proyecto(self):
        self.assertTrue(str(entorno.MODELOS).startswith(str(entorno.RAIZ)))
        self.assertEqual(Path(os.environ["HF_HOME"]), entorno.HF)
        self.assertEqual(entorno.HUB, entorno.HF / "hub")
        self.assertTrue(entorno.HUB.is_dir())

    def test_ruta_local_o_id(self):
        self.assertEqual(entorno.ruta("no-existe-este-modelo"), "no-existe-este-modelo")


class ConfigTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = config.detectar()

    def test_plan_completo(self):
        for clave in ("hardware", "chat", "vision", "embeddings", "ocr", "notas"):
            self.assertIn(clave, self.plan)
        self.assertIn(self.plan["chat"]["motor"], ("mlx", "openai"))
        self.assertIn(self.plan["embeddings"]["device"], ("mps", "cuda", "cpu"))

    def test_resumen_muestra_modelos(self):
        texto = config.resumen(self.plan)
        self.assertIn("modelos", texto)
        self.assertIn(str(entorno.HUB), texto)

    def test_huella_cambia_con_el_equipo(self):
        copia = {**self.plan, "hardware": dict(self.plan["hardware"], ram_gb=999)}
        self.assertNotEqual(config._huella(self.plan), config._huella(copia))


class BackendsTest(unittest.TestCase):
    def test_url_chat(self):
        self.assertEqual(backends._url_chat("http://x/v1"), "http://x/v1/chat/completions")
        self.assertEqual(backends._url_chat("http://x/"), "http://x/v1/chat/completions")

    def test_limpiar_quita_razonamiento(self):
        self.assertEqual(backends._limpiar(" hola "), "hola")
        self.assertEqual(backends._limpiar("ok"), "ok")

    def test_caption_sin_motor(self):
        from unittest import mock
        with mock.patch.object(backends, "plan", return_value={"vision": {"motor": None}}):
            with self.assertRaises(RuntimeError):
                backends.caption("no-existe.jpg")

    def test_ocr_sin_backend(self):
        from unittest import mock
        with mock.patch.object(backends, "plan", return_value={"ocr": {"backend": None}}):
            self.assertEqual(backends.ocr("no-existe.png"), "")


class ServerTest(unittest.TestCase):
    def test_json_de(self):
        self.assertEqual(server._json_de('texto {"a": 1} mas'), {"a": 1})
        self.assertIsNone(server._json_de("sin json"))

    def test_anios_inventados(self):
        params = {"anio_a": 2025, "anio_b": 2024}
        self.assertIsNone(server._sin_anios_inventados("como nos fue", params)["anio_a"])
        params = {"anio_a": 2025, "anio_b": 2024}
        self.assertEqual(server._sin_anios_inventados("compara 2025 con 2024", params)["anio_a"], 2025)

    def test_cantidad_inventada(self):
        self.assertIsNone(server._sin_anios_inventados("y cuanto cuesta?", {"cantidad": 200})["cantidad"])
        self.assertEqual(server._sin_anios_inventados("y 500?", {"cantidad": 500})["cantidad"], 500)
        self.assertEqual(server._sin_anios_inventados("doscientos guantes", {"cantidad": 200})["cantidad"], 200)

    def test_imagen_fuera_de_rag(self):
        from fastapi import HTTPException
        with self.assertRaises(HTTPException) as e:
            server.ruta_imagen("/etc/passwd")
        self.assertEqual(e.exception.status_code, 403)

    def test_imagen_no_imagen(self):
        from fastapi import HTTPException
        with self.assertRaises(HTTPException) as e:
            server.ruta_imagen(str(RAIZ / "herramientas.py"))
        self.assertEqual(e.exception.status_code, 415)

    def test_imagen_inexistente(self):
        from fastapi import HTTPException
        with self.assertRaises(HTTPException) as e:
            server.ruta_imagen(str(RAIZ / "data" / "salida" / "no-existe.png"))
        self.assertEqual(e.exception.status_code, 404)


class SesionTest(unittest.TestCase):
    def test_continuacion(self):
        for pregunta in ("y en el sur?", "Y de 200?", "ahora en el norte",
                         "tambien los martillos", "entonces cuanto hay"):
            self.assertTrue(server._continuacion(pregunta), pregunta)

    def test_no_es_continuacion(self):
        for pregunta in ("hay martillos en la bodega 2?", "cuanto cuesta el cable 12?",
                         "quien autoriza una compra de 80 mil pesos?"):
            self.assertFalse(server._continuacion(pregunta), pregunta)

    def test_hereda_producto_y_almacen(self):
        anterior = {"herramienta": "existencia",
                    "params": {"producto": "cable calibre 12 (metro)", "almacen": "norte"}}
        params = server._heredar("y en el sur?", "existencia", {}, anterior)
        self.assertEqual(params["producto"], "cable calibre 12 (metro)")
        self.assertEqual(params["almacen"], "sur")

    def test_hereda_producto_entre_herramientas(self):
        anterior = {"herramienta": "precio", "params": {"producto": "guante de carnaza"}}
        params = server._heredar("y cuanto hay?", "existencia", {}, anterior)
        self.assertEqual(params["producto"], "guante de carnaza")

    def test_hereda_producto_si_no_se_menciona(self):
        anterior = {"herramienta": "existencia",
                    "params": {"producto": "cable calibre 12 (metro)", "almacen": "sur"}}
        params = server._heredar("y cuanto cuesta?", "precio",
                                 {"producto": "guante de carnaza", "cantidad": 200}, anterior)
        self.assertEqual(params["producto"], "cable calibre 12 (metro)")
        self.assertEqual(params["cantidad"], 200)

    def test_conserva_producto_mencionado(self):
        anterior = {"herramienta": "existencia",
                    "params": {"producto": "cable calibre 12 (metro)", "almacen": "norte"}}
        params = server._heredar("y los martillos?", "existencia",
                                 {"producto": "martillo de una libra"}, anterior)
        self.assertEqual(params["producto"], "martillo de una libra")

    def test_no_hereda_sin_continuacion(self):
        anterior = {"herramienta": "precio", "params": {"producto": "guante de carnaza"}}
        params = server._heredar("cuanto cuesta el casco?", "precio", {}, anterior)
        self.assertNotIn("producto", params)

    def test_herramienta_de_continuacion(self):
        anterior = {"herramienta": "existencia", "params": {"producto": "cable calibre 12 (metro)"}}
        self.assertEqual(server._herramienta_continuacion("y en el sur?", anterior), "existencia")
        self.assertEqual(server._herramienta_continuacion("y cuanto cuesta?", anterior), "precio")

    def test_politica_sigue_en_politica(self):
        anterior = {"herramienta": "politica", "params": {}}
        self.assertEqual(server._herramienta_continuacion("y si llevo 6 anos?", anterior), "politica")
        self.assertEqual(server._herramienta_continuacion("y el ano pasado?", anterior), "comparativa")


if __name__ == "__main__":
    unittest.main()
