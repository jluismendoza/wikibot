"""Pruebas con respuestas simuladas (no usan la red): python -m unittest discover pruebas"""
import copy, json, sys, tempfile, unittest
from datetime import datetime, timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import bot

CFG = json.loads((bot.RAIZ / "config.json").read_text("utf-8"))
T0 = datetime(2027, 1, 5, 5, 17, tzinfo=bot.CARACAS)  # martes


LUGAR = "lugar:" + __import__("hashlib").md5(b"Digitaliza Cabudare 2.jpg").hexdigest()[:12]


class Falsa(bot.Red):
    def __init__(self):
        self.pausa = 0
        self.caida = set()
        self.contribs, self.commons, self.datos = [], [], []
        self.wd, self.ents, self.otros = None, {}, {}
        self.propias = {"Digitaliza Cabudare 1.jpg": "Vista de la Iglesia Tres", "Digitaliza Cabudaré 1.jpg": "Vista de la Iglesia Tres", "Digitaliza Cabudare 2.jpg": "Digitaliza Cabudare 2025"}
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
        if self.wd is None and ("SAMPLE(?dd)" in q or "wikibase:sitelinks" in q or "VALUES" in q): return []
        if "SAMPLE(?dd)" in q: return self.wd["elementos"] if "wd:Q1 " in q else []
        if "wikibase:sitelinks" in q: return self.wd["faltan"] if "en.wikipedia" in q else []
        if "P225 ?n . FILTER" in q: return [{"item": "http://e/Q30", "n": "Boana crepitans"}]
        if "P183" in q: return []
        if "P105" in q: return [{"item": "http://e/Q31", "n": "Boana crepitans"}]
        if "VALUES ?g" in q or "DISTINCT ?t WHERE" in q: return []
        if "wd:Q1 " not in q: return []
        return [{"item": "x", "t": t, "pt": "Point(-69.3 10.06)", **({"img": "http://c/Plaza%20Uno%20vista.jpg"} if t == "Plaza Uno" else {})} for t in ("Plaza Uno", "Plaza Dos", "Universidad Yacambú", "Iglesia Tres")]

    def json(self, url, p, intentos=5):
        if "wikidata.org" in url:
            if "wikidata" in self.caida: raise bot.ErrorApi("wikidata caida")
            return {"entities": {q: self.ents.get(q, {}) for q in p["ids"].split("|")}}
        if self.wd and "Boana" in p["query.bibliographic"]:
            return {"message": {"items": [{"title": [f"Canto de Boana crepitans {i}"], "DOI": f"10.2/{i}", "container-title": [f"Revista {'ABCD'[i % 4]}"]} for i in range(5)]}}
        return {"message": {"items": [{"title": ["Iglesia Tres: un templo levantado por vecinos"], "DOI": "10.1/x", "issued": {"date-parts": [[2001]]}},
                                      {"title": ["Aves de la Iglesia Tres"], "DOI": "10.1/y"}]}}

    def wiki(self, host, **p):
        if host in self.caida: raise bot.ErrorApi("caida")
        l, pr = p.get("list"), p.get("prop", "")
        if l == "users": yield {"users": [{"editcount": {bot.COMMONS: 3000, "www.wikidata.org": 170}.get(host, 90 + len(self.contribs))}]}; return
        if host == "www.wikidata.org": yield {"usercontribs": self.datos}; return
        if l == "logevents": yield {"logevents": [{}] if p["letitle"] == "Borrado" else []}; return
        if pr == "info" and "inprop" in p: yield {"pages": [{"title": p["titles"], "missing": True}]}; return
        if host == "en.wikipedia.org":
            yield {"pages": [{"title": t, "length": 5000, "categories": [], "revisions": [{"slots": {"main": {"content": self.otros[t]}}}]} for t in p["titles"].split("|")]}; return
        if pr == "coordinates" and host != bot.COMMONS: yield {"pages": [{"title": t, "coordinates": [{"lat": 10.123456, "lon": -69.5}]} for t in p["titles"].split("|")]}; return
        if host == bot.COMMONS:
            if l == "usercontribs":
                yield {"usercontribs": self.commons}
            elif l == "categorymembers" and "file" in p["cmtype"] and "subcat" in p["cmtype"]:
                yield {"categorymembers": [{"ns": 14, "title": "Category:Digitaliza Cabudare 2025"}] if p["cmtitle"].endswith("Tu Ciudad") else
                       [{"ns": 6, "title": "File:" + n} for n in self.propias]}
            elif "globalusage" in pr and not p.get("generator"):
                yield {"pages": [{"title": t, "categories": [{"title": "Category:Digitaliza Cabudare 2025"}], "imageinfo": [{"width": 3000, "mime": "image/jpeg",
                                  "extmetadata": {"ImageDescription": {"value": self.propias[t[5:]]}}}]} for t in p["titles"].split("|")]}
            elif l == "geosearch":
                yield {"geosearch": [{"title": "File:Plaza Uno lejos.jpg"}]}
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
        elif p.get("tltemplates"): yield {"pages": []}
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
    def acum(self): return bot.leer("acumuladas.json", {})["tarjetas"]

    def test_primera_corrida(self):
        d = self.corre()
        self.assertEqual(self.ids(d), ["propia:4", "cita:4", "cita:8", "foto:1", LUGAR])  # sin la Yacambu, sin la que ya tiene foto, sin persona viva
        self.assertEqual([f["archivo"] for f in d["tarjetas"][3]["fotos"]], ["Plaza Uno vista.jpg"])  # la de 160 km se descarta
        self.assertTrue(d["tarjetas"][3]["fotos"][0]["segura"])
        self.assertEqual(d["tarjetas"][0]["fotos"][0]["archivo"], "Digitaliza Cabudare 1.jpg")
        h = (bot.DATOS / "HOY.md").read_text("utf-8")
        self.assertIn("## 1. Iglesia Tres", h); self.assertIn("¿Qué lugar es este?", h); self.assertEqual(len(d["hoy"]), 4); self.assertEqual(d["semana"], [LUGAR])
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
        self.r.arts["Iglesia Tres"]["images"].append("Archivo:Digitaliza Cabudare 1.jpg")
        self.r.commons = [{"title": "File:Digitaliza Cabudare 2.jpg", "timestamp": "2027-01-05T22:00:00Z"}]
        self.r.propias["Digitaliza Cabudare 2.jpg"] = "Fachada de Plaza Dos"
        d = self.corre(1); m = bot.leer("metricas.json", {})["actual"]
        self.assertEqual(sorted(d["hechas"]), sorted(["foto:1", "propia:4", LUGAR]))           # la cita se edito pero el aviso sigue
        self.assertEqual(self.ids(d), ["propia:2"])  # la foto identificada ya tiene articulo
        self.assertEqual(list(self.acum()), ["cita:4", "cita:8", "propia:2"])  # lo no resuelto espera; lo comprobado sale
        self.assertEqual((m["revertidas"], m["fotos_puestas"], m["citas_puestas"], m["ediciones"]), (1, 2, 0, 92))

    def test_caida_conserva_cola(self):
        a = self.ids(self.corre())
        self.r.caida = {"wikidata", CFG["wiki"], bot.COMMONS}
        d = self.corre(1)
        self.assertEqual({*self.ids(d), *self.acum()}, {*a}); self.assertTrue(d["avisos"])

    def con_wikidata(self):
        self.r.propias["Digitaliza rana.jpg"] = "Rana platanera (Boana crepitans) en el río"
        self.r.propias["Digitaliza frasco.jpg"] = "Frasco con muestra de Boana crepitans"
        e = lambda q, l, **k: {"item": "http://e/" + q, "l": l, "tipo": "http://e/Q90", "mun": "http://e/Q91", **k}
        self.r.arts["Capilla"] = {"pageid": 20, "v": 5, "images": ["Archivo:Capilla.jpg"], "txt": "{{Ficha\n| fundación = {{fecha|3|5|1890}}\n}} Se fundó en 1890."}
        self.r.wd = {"elementos": [e("Q10", "Iglesia Tres", d="x", fecha="1", pt="Point(-69.3 10.06)"), e("Q11", "Capilla", art="Capilla", d="x"),
                                   e("Q12", "Ermita", pt="Point(-69 10)"), e("Q13", "Universidad Yacambú")],
                     "faltan": [{"item": "http://e/Q40", "t": "Good Lake", "n": "9"}, {"item": "http://e/Q41", "t": "Gone Lake", "n": "8"}, {"item": "http://e/Q42", "t": "2019 election", "n": "99"}, {"item": "http://e/Q43", "t": "Poor Lake", "n": "7"}]}
        refs = "".join(f"<ref>https://s{i}.org/a</ref>" for i in range(4))
        self.r.otros = {"Good Lake": "word " * 200 + refs, "Gone Lake": "word " * 200 + refs, "Poor Lake": "word " * 200}
        et = lambda t: {"labels": {"es": {"value": t}}}
        self.r.ents = {"Q90": et("iglesia"), "Q91": et("Municipio Iribarren"), "Q40": et("Lago Bueno"), "Q41": et("Borrado")}

    def test_datos_y_nuevos(self):
        self.con_wikidata(); d = self.corre(); por = {c["id"]: c for c in d["tarjetas"]}
        self.assertEqual({i for i in por if i[:4] == "dato"}, {"dato:Q10-P18", "dato:Q30-P18", "dato:Q11-P625", "dato:Q11-P571", "dato:Q12-Des"})
        self.assertEqual([f["archivo"] for f in por["dato:Q30-P18"]["fotos"]], ["Digitaliza rana.jpg"])  # el frasco no vale
        self.assertIn("Q11%7CP571%7C%2B1890-05-03T00%3A00%3A00Z%2F11%7CS143%7CQ8449", por["dato:Q11-P571"]["rapido"])
        self.assertIn("%4010.12346%2F-69.5", por["dato:Q11-P625"]["rapido"])
        self.assertEqual(por["dato:Q12-Des"]["valor"], "iglesia en el municipio Iribarren, Venezuela")
        self.assertEqual([c["titulo"] for c in d["tarjetas"] if c["tipo"] == "traduccion"], ["Lago Bueno"])  # sin el borrado, sin el pobre, sin elecciones
        self.assertEqual(len(por["articulo:Q31"]["fuentes"]), 5)
        self.assertEqual(list(d["por_dia"]), ["propia", CFG["plan"]["alternas"][T0.toordinal() % 2], "dato"])
        self.assertEqual((d["semana"][0], d["mes"]), ("traduccion:Q40", ["articulo:Q31"]))
        self.assertIn("Esta semana: Lago Bueno", (bot.DATOS / "HOY.md").read_text("utf-8"))
        self.r.datos = [{"title": q, "timestamp": "2027-01-05T20:00:00Z"} for q in ("Q10", "Q12")]
        self.r.contribs = [{"title": "Lago Bueno", "timestamp": "2027-01-05T20:00:00Z", "tags": []}]
        self.r.ents.update(Q10={"claims": {"P18": [1]}}, Q12={"claims": {}, "descriptions": []})
        d = self.corre(1); m = bot.leer("metricas.json", {})["actual"]
        self.assertEqual(sorted(d["hechas"]), ["dato:Q10-P18", "traduccion:Q40"])
        self.assertEqual((m["datos_puestos"], m["articulos_creados"], m["ed_wikidata"], m["ed_commons"]), (1, 1, 170, 3000))

    def test_caida_conserva_lo_nuevo(self):
        self.con_wikidata(); a = self.ids(self.corre()); self.r.caida = {"wikidata"}
        self.assertEqual({*self.ids(self.corre(1)), *self.acum()}, {*a})

    def test_fechas(self):
        import datos
        f = lambda t: datos.fecha_de_ficha("{{Ficha\n| fundación = " + t + "\n}} Fundada en 1652, 1577 y 1700.")
        self.assertEqual(f("[[1652]]<ref>de 1999</ref>"), ("1652", "+1652-00-00T00:00:00Z/9")); self.assertEqual(f("8 de enero de 1577")[1], "+1577-01-08T00:00:00Z/11")
        for t in ("siglo XIX", "1890 o 1895", "hacia 1700", ""): self.assertIsNone(f(t))

    def test_acumula(self):
        self.con_wikidata(); uno = self.corre(); otra = self.corre()
        self.assertEqual(uno["hoy"], otra["hoy"])                      # repetir la corrida no cambia las del dia
        self.assertEqual(len(uno["hoy"]), 4)
        dos = self.corre(1)
        self.assertTrue(dos["hoy"]); self.assertFalse({*uno["hoy"]} & {*dos["hoy"]})  # cada dia trae otras
        self.assertEqual((uno["semana"], uno["mes"]), (dos["semana"], dos["mes"]))    # las largas no cambian a mitad de semana
        a = self.acum(); self.assertTrue({*uno["hoy"], *dos["hoy"]} <= {*a})
        self.assertEqual([a[uno["hoy"][0]]["mostrada"], a[dos["hoy"][0]]["mostrada"]], ["2027-01-05", "2027-01-06"])
        self.corre(200); self.assertIn(uno["hoy"][0], self.acum())     # sigue pendiente meses despues
        d = self.corre(366); self.assertIn(uno["hoy"][0], self.ids(d))  # al ano vuelve a ofrecerse

    def test_rescata_lo_anterior(self):
        uno = self.corre(); (bot.DATOS / "acumuladas.json").unlink()
        e = bot.leer("estado.json", {}); [o.pop("mostrada", None) for o in e["ofrecidas"].values()]; bot.guardar("estado.json", e)
        self.corre(1); self.assertEqual({self.acum()[i]["mostrada"] for i in uno["hoy"]}, {"2027-01-05"})

    def test_lo_no_mostrado_no_vence(self):
        self.assertTrue(bot.disponible({"ofrecidas": {"cita:1": {"desde": "2026-01-01"}}}, CFG, "cita:1", T0.date()))

    def test_frase(self):
        t = "Intro.\n== Uno ==\nTexto.\n=== Dos ===\nEl 13 de agosto de 1942 sanciona un nuevo Código Civil de Venezuela.<ref name=a/>{{cita requerida}}"
        f = bot.frases_sin_cita(t, bot.patron_cita(CFG))[0]
        self.assertEqual((f["seccion"], f["n_seccion"], f["con_ref"]), ("Dos", 2, True))
        self.assertEqual(bot.tema(CFG, "Isaías Medina Angarita", f["frase"]), '"Código Civil" 1942')
        self.assertIn("%2213+de+agosto+de+1942%22", bot.busquedas(CFG, "Isaías Medina Angarita", f["frase"])[0]["url"])
        self.assertTrue(bot.url_editar(CFG, "X", 2).endswith("?veaction=edit&section=2"))
        self.assertIn("#:~:text=El%2013%20de%20agosto%20de,", bot.url_frase(CFG, "X", f["frase"]))

    def test_telegram(self):
        import os
        visto = []
        resp = type("R", (), {"status_code": 200})
        dia = [{"id": "cita:7", "tipo": "cita", "titulo": "A <b> & C", "editar": "https://x/?a=1&b=2"}]
        hoy = T0.date()
        self.assertFalse(bot.avisar(CFG, dia, hoy, lambda *a, **k: visto.append(k)))
        os.environ.update(TELEGRAM_TOKEN="t", TELEGRAM_CHAT_ID="1")
        try:
            for h in (3, 7): self.assertTrue(bot.avisar(CFG, dia, hoy, lambda *a, **k: visto.append(k) or resp, hora=h))
        finally: del os.environ["TELEGRAM_TOKEN"], os.environ["TELEGRAM_CHAT_ID"]
        self.assertEqual([v["json"]["disable_notification"] for v in visto], [True, False]); self.assertIn("#cita:7\">A &lt;b&gt; &amp; C", visto[0]["json"]["text"])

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
