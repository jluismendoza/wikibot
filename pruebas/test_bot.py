"""Pruebas con respuestas simuladas (no usan la red): python -m unittest discover pruebas"""
import copy, json, sys, tempfile, unittest
from datetime import datetime, timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import bot

CFG = json.loads((bot.RAIZ / "config.json").read_text("utf-8"))
T0 = datetime(2027, 1, 5, 5, 17, tzinfo=bot.CARACAS)  # martes


class Falsa(bot.Red):
    def __init__(self):
        self.pausa = 0
        self.caida = set()
        self.contribs = []
        self.arts = {
            "Plaza Uno": {"pageid": 1, "v": 90, "images": ["Archivo:Mapa de Lara.png"], "txt": ""},
            "Plaza Dos": {"pageid": 2, "v": 50, "images": ["Archivo:Plaza.jpg"], "txt": ""},
            "Universidad Yacambú": {"pageid": 3, "v": 999, "images": [], "txt": ""},
            "Iglesia Tres": {"pageid": 4, "v": 70, "images": [], "txt": "Intro.\n== Historia ==\nEl templo es amplio. Fue levantado en 1890 por los [[vecino]]s del pueblo.{{Cita requerida|date=1}}\n"},
            "Persona": {"pageid": 5, "v": 9999, "images": [], "cats": ["Categoría:Personas vivas", "Categoría:Venezolanos"], "txt": "Una frase bastante larga sobre alguien.{{cita requerida}}"},
            "Mérida (España)": {"pageid": 6, "v": 800, "images": [], "cats": ["Categoría:Mérida (España)"], "txt": "Una frase bastante larga sobre otra ciudad.{{cita requerida}}"},
            "Chavismo": {"pageid": 7, "v": 800, "images": [], "cats": ["Categoría:Política de Venezuela"], "txt": "Una frase bastante larga sobre política.{{cita requerida}}"},
            "Museo": {"pageid": 8, "v": 900, "images": [], "cats": ["Categoría:Museos de Venezuela"], "txt": "== Sede ==\nTuvo su primera&nbsp;sede en una casona del centro.{{cita requerida}}"},
        }

    def sparql(self, q):
        if "wikidata" in self.caida: raise bot.ErrorApi("wikidata caida")
        if "wd:Q1 " not in q: return []
        return [{"item": "x", "t": t, "pt": "Point(-69.3 10.06)"} for t in ("Plaza Uno", "Plaza Dos", "Universidad Yacambú", "Iglesia Tres")]

    def json(self, url, p):
        return {"message": {"items": [{"title": ["Iglesia Tres: un templo levantado por vecinos"], "DOI": "10.1/x", "issued": {"date-parts": [[2001]]}},
                                      {"title": ["Aves de la Iglesia Tres"], "DOI": "10.1/y"}]}}

    def wiki(self, host, **p):
        if host in self.caida: raise bot.ErrorApi("caida")
        l, pr = p.get("list"), p.get("prop", "")
        if host == bot.COMMONS:
            if l == "search":
                yield {"search": [{"title": "File:Plaza Uno vista.jpg"}, {"title": "File:Plaza Uno lejos.jpg"}] if "Plaza Uno" in p["srsearch"] else []}
            elif l == "geosearch":
                yield {"geosearch": []}
            elif l == "categorymembers":
                yield {"categorymembers": [{"title": "Category:Sub"}] if "Centro" in p["cmtitle"] else []}
            elif p.get("generator"):
                yield {"pages": [{"title": "File:A.jpg", "globalusage": [{"wiki": "es.wikipedia.org", "ns": "0", "title": "Plaza_Dos"}, {"wiki": "meta.wikimedia.org", "ns": "0", "title": "Z"}]}, {"title": "File:B.jpg"}]}
            else:
                yield {"pages": [{"title": t, "imageinfo": [{"mime": "image/jpeg", "width": 3000, "thumburl": "https://x/y.jpg", "descriptionurl": "https://c/x", "extmetadata": {"Artist": {"value": "<a>Fran</a>"}, "LicenseShortName": {"value": "CC BY-SA 4.0"}}}],
                                  "coordinates": [{"lat": 10.0601 if "vista" in t else 8.6, "lon": -69.3}]} for t in p["titles"].split("|")]}
            return
        if l == "search": yield {"search": [{"title": x} for x in ("Iglesia Tres", "Persona", "Mérida (España)", "Chavismo", "Museo")]}
        elif l == "usercontribs": yield {"usercontribs": self.contribs}
        elif l == "users": yield {"users": [{"editcount": 90 + len(self.contribs)}]}
        elif p.get("redirects"): yield {"pages": [{"title": "Lara", "pageprops": {"wikibase_item": "Q1" if "Lara" in p["titles"] else "Q2"}}]}
        else:
            for t in p["titles"].split("|"):  # un bloque por articulo: prueba la union
                a = self.arts[t]
                yield {"pages": [{"title": t, "pageid": a["pageid"], "images": [{"title": i} for i in a["images"]],
                                  "categories": [{"title": c} for c in a.get("cats", [])]}]}
                yield {"pages": [{"title": t, "pageid": a["pageid"], "pageviews": {"2027-01-01": a["v"], "2027-01-02": None},
                                  "revisions": [{"slots": {"main": {"content": a["txt"]}}}]}]}


class Pruebas(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); bot.DATOS = Path(self.t.name); self.r = Falsa()
    def tearDown(self): self.t.cleanup()
    def corre(self, dias=0):
        bot.correr(self.r, copy.deepcopy(CFG), T0 + timedelta(days=dias)); return bot.leer("tarjetas.json", {})
    def ids(self, d): return [c["id"] for c in d["tarjetas"]]

    def test_primera_corrida(self):
        d = self.corre()
        self.assertEqual(self.ids(d), ["foto:1", "cita:4", "cita:8"])  # sin la Yacambu, sin la que ya tiene foto, sin persona viva
        self.assertEqual([f["archivo"] for f in d["tarjetas"][0]["fotos"]], ["Plaza Uno vista.jpg"])  # la de 160 km se descarta
        self.assertTrue(d["tarjetas"][0]["fotos"][0]["segura"])
        h = (bot.DATOS / "HOY.md").read_text("utf-8")
        self.assertIn("## 1. Plaza Uno", h); self.assertIn("> Fue levantado en 1890", h)
        c = d["tarjetas"][1]
        self.assertEqual(d["tarjetas"][2]["frase"], "Tuvo su primera sede en una casona del centro.")
        self.assertEqual((c["frase"], c["seccion"]), ("Fue levantado en 1890 por los vecinos del pueblo.", "Historia"))
        self.assertEqual(len(c["fuentes"]), 1)
        m = bot.leer("metricas.json", {})["actual"]
        self.assertEqual((m["fotos_total"], m["fotos_en_uso"], m["articulos"], m["visitas_30d"]), (2, 1, 1, 50))

    def test_comprueba_aportes(self):
        self.corre()
        self.r.contribs = [{"title": "Plaza Uno", "timestamp": "2027-01-05T20:00:00Z", "tags": []},
                           {"title": "Iglesia Tres", "timestamp": "2027-01-05T21:00:00Z", "tags": ["mw-reverted"]}]
        self.r.arts["Plaza Uno"]["images"].append("Archivo:Plaza Uno vista.jpg")
        d = self.corre(1); m = bot.leer("metricas.json", {})["actual"]
        self.assertEqual(d["hechas"], ["foto:1"])           # la cita se edito pero el aviso sigue
        self.assertEqual(self.ids(d), ["cita:4", "cita:8"])
        self.assertEqual((m["revertidas"], m["fotos_puestas"], m["citas_puestas"], m["ediciones"]), (1, 1, 0, 92))

    def test_caida_conserva_cola(self):
        a = self.ids(self.corre())
        self.r.caida = {"wikidata", CFG["wiki"], bot.COMMONS}
        d = self.corre(1)
        self.assertEqual(self.ids(d), a); self.assertTrue(d["avisos"])

    def test_descanso(self):
        self.corre(); self.assertEqual(self.ids(self.corre(25)), []); self.assertIn("foto:1", self.ids(self.corre(120)))

    def test_reintenta_si_esta_ocupado(self):
        class S:
            n = 0
            def get(s, url, params, timeout):
                s.n += 1
                d = {"error": {"code": "x", "info": "Search is currently too busy."}} if s.n == 1 else {"query": {"ok": 1}}
                return type("R", (), {"status_code": 200, "json": lambda _: d, "headers": {}})()
        r = bot.Red("a@b.c", 0); r.s = S()
        dormir, bot.time.sleep = bot.time.sleep, lambda s: None
        try: self.assertEqual(next(r.wiki("h"))["ok"], 1)
        finally: bot.time.sleep = dormir

    def test_paginacion_y_error(self):
        class S:
            n = 0
            def get(s, url, params, timeout):
                s.n += 1
                d = {"query": {"x": s.n}, **({"continue": {"c": 1}} if s.n == 1 else {})}
                return type("R", (), {"status_code": 200, "json": lambda _: d, "headers": {}})()
        r = bot.Red("a@b.c", 0); r.s = S()
        self.assertEqual([q["x"] for q in r.wiki("h")], [1, 2])


if __name__ == "__main__":
    unittest.main()
