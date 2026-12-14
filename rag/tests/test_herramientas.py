"""Pruebas de herramientas: validacion, dominio, SQL y graficas unicas."""

import json
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import datos  # noqa: E402
import graficas as G  # noqa: E402
import herramientas as H  # noqa: E402


def setUpModule():
    if not H.DB.exists():
        datos.crear()


def casos():
    ruta = RAIZ / "casos_herramientas.jsonl"
    return [json.loads(l) for l in ruta.read_text(encoding="utf-8").splitlines() if l.strip()]


class ValidarTest(unittest.TestCase):
    def test_precio_valido(self):
        limpio, error = H.validar("precio", {"producto": "guante de carnaza", "cantidad": "200"})
        self.assertIsNone(error)
        self.assertEqual(limpio["cantidad"], 200)
        self.assertEqual(limpio["producto"], "guante de carnaza")

    def test_falta_obligatorio(self):
        limpio, error = H.validar("precio", {})
        self.assertIsNone(limpio)
        self.assertIn("producto", error)

    def test_entero_invalido(self):
        limpio, error = H.validar("precio", {"producto": "guante", "cantidad": "muchos"})
        self.assertIsNone(limpio)
        self.assertIn("entero", error)

    def test_canonico(self):
        self.assertEqual(H.canonico("cable 12"), "cable calibre 12 (metro)")


class DominioTest(unittest.TestCase):
    def test_comparativas_reales_pasan(self):
        for caso in casos():
            if caso["herramienta"] == "comparativa":
                self.assertIsNone(H.revisar_dominio("comparativa", caso["pregunta"]),
                                  caso["pregunta"])

    def test_fuera_de_tema_se_frena(self):
        for pregunta in ("quien gano el mundial 2026?", "escribe un poema sobre el mar",
                         "cual es la capital de Francia?"):
            self.assertIsNotNone(H.revisar_dominio("comparativa", pregunta), pregunta)

    def test_otras_herramientas_no_se_tocan(self):
        self.assertIsNone(H.revisar_dominio("existencia", "quien gano el mundial"))


class EjecutarTest(unittest.TestCase):
    def test_existencia(self):
        r = H.ejecutar("existencia", {"producto": "cable calibre 12", "almacen": "norte"})
        self.assertIsNone(r["error"])
        self.assertIn("480", r["resumen"])
        self.assertTrue(r["tabla"]["filas"])

    def test_producto_inexistente_no_adivina(self):
        r = H.ejecutar("precio", {"producto": "iphone"})
        self.assertEqual(r["error"], "aclaracion")
        self.assertIn("No encontré", r["resumen"])

    def test_graficas_no_se_pisan(self):
        a = H.ejecutar("precio", {"producto": "guante de carnaza", "cantidad": 200})
        b = H.ejecutar("precio", {"producto": "guante de carnaza", "cantidad": 200})
        pa, pb = a["grafica"]["archivo"], b["grafica"]["archivo"]
        self.assertNotEqual(pa, pb)
        self.assertTrue(Path(pa).is_file() and Path(pb).is_file())

    def test_comparativa(self):
        r = H.ejecutar("comparativa", {"metrica": "ventas", "mes": 11})
        self.assertIsNone(r["error"])
        self.assertIn("2026", r["resumen"])
        self.assertTrue(Path(r["grafica"]["archivo"]).is_file())

    def test_precio_redaccion(self):
        r = H.ejecutar("precio", {"producto": "guante de carnaza", "cantidad": 200})
        self.assertIn("{bold: $73.95}", r["resumen"])
        self.assertIn("{bold: $14,790}", r["resumen"])
        self.assertNotIn("{bold", H.texto_plano(r["resumen"]))


class GraficasTest(unittest.TestCase):
    def test_titulo_case(self):
        self.assertEqual(G.titulo_case("precio por volumen: guante de carnaza"),
                         "Precio por Volumen: Guante de Carnaza")
        self.assertEqual(G.titulo_case("existencias de tubo pvc 1/2"),
                         "Existencias de Tubo PVC 1/2")

    def test_etiqueta_tramo(self):
        self.assertEqual(H.etiqueta_tramo(500, "par").replace("\n", " "),
                         "Más de 500 pares")
        self.assertEqual(H.etiqueta_tramo(1, "par"), "Precio de lista")


class VacacionesTest(unittest.TestCase):
    def test_regla(self):
        esperado = {1: 12, 2: 14, 3: 16, 4: 18, 5: 20, 6: 22, 11: 24, 16: 26, 21: 28}
        for anios, dias in esperado.items():
            self.assertEqual(H.dias_vacaciones(anios), dias, anios)

    def test_herramienta(self):
        r = H.ejecutar("vacaciones", {"anios": 4})
        self.assertIsNone(r["error"])
        self.assertIn("18 días", r["resumen"])

    def test_redirigir_solo_la_cuenta(self):
        self.assertEqual(H.redirigir("politica", "cuantos dias de vacaciones si llevo 4 anios"),
                         "vacaciones")
        self.assertEqual(H.redirigir("politica", "como pido vacaciones"), "politica")
        self.assertEqual(H.redirigir("politica", "prima vacacional con 4 anios"), "politica")
        self.assertEqual(H.redirigir("existencia", "cuantos dias de vacaciones llevo 4 anios"),
                         "existencia")


if __name__ == "__main__":
    unittest.main()
