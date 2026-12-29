#!/usr/bin/env python3
# Baquiano - propone aportes sobre un pais en Wikipedia. Solo lee: nunca edita.
# Copyright (C) 2026 Centro Latinoamericano de Investigaciones sobre Internet (CLISI)
# Licencia AGPL-3.0-only con condicion adicional de atribucion (ver AVISO.md).
import html, json, math, re, sys, time, unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote, unquote, urlencode

VERSION = "0.1.2-beta"
RAIZ = Path(__file__).resolve().parent
DATOS = RAIZ / "docs" / "data"
CARACAS = timezone(timedelta(hours=-4))
COMMONS = "commons.wikimedia.org"
NO_ES_FOTO = re.compile(r"mapa|\bmap\b|location|locator|flag|bandera|escudo|coat of arms|logo|icon|"
                        r"relief|blank|disambig|himno|\bhoja \d+|firma|signature|question|edit-clear|symbol|sello", re.I)
RASTER = re.compile(r"\.(jpe?g|png|webp|tiff?)$", re.I)


class ErrorApi(Exception):
    pass


class Red:
    """Acceso de solo lectura, sin contrasena, con pausas y reintentos."""

    def __init__(self, contacto, pausa=1.0):
        import requests
        self.s = requests.Session()
        self.s.headers["User-Agent"] = f"BaquianoCLISI/{VERSION} (https://clisi.org; {contacto}) python-requests"
        self.pausa = pausa

    def json(self, url, params):
        import requests
        espera, fallo = 5, ""
        for _ in range(5):
            time.sleep(self.pausa)
            try:
                r = self.s.get(url, params=params, timeout=90)
            except requests.RequestException as e:
                fallo = type(e).__name__
            else:
                if r.status_code == 200:
                    try:
                        d = r.json()
                    except ValueError:
                        raise ErrorApi(f"{url}: la respuesta no es JSON")
                    if isinstance(d, dict) and d.get("error"):
                        if d["error"].get("code") not in ("maxlag", "ratelimited") and "busy" not in str(d["error"]):
                            raise ErrorApi(f"{url}: {d['error'].get('info', d['error'])}")
                        fallo = d["error"].get("code", "ocupado")
                    else:
                        return d
                elif r.status_code == 429 or r.status_code >= 500:
                    fallo = f"HTTP {r.status_code}"
                    ra = r.headers.get("Retry-After", "")
                    if ra.isdigit():
                        espera = max(espera, min(int(ra), 120))
                else:
                    raise ErrorApi(f"{url}: HTTP {r.status_code}")
            time.sleep(espera)
            espera = min(espera * 2, 120)
        raise ErrorApi(f"{url}: sin respuesta tras 5 intentos ({fallo})")

    def wiki(self, host, **p):
        """Consulta la API de MediaWiki siguiendo la paginacion; devuelve cada bloque."""
        p = {"action": "query", "format": "json", "formatversion": 2, "maxlag": 5, **p}
        sigue = {}
        while True:
            d = self.json(f"https://{host}/w/api.php", {**p, **sigue})
            yield d.get("query", {})
            sigue = d.get("continue")
            if not sigue:
                return

    def sparql(self, q):
        d = self.json("https://query.wikidata.org/sparql", {"query": q, "format": "json"})
        return [{k: v["value"] for k, v in f.items()} for f in d["results"]["bindings"]]


# ---------- utilidades ----------
def lotes(xs, n):
    xs = list(xs)
    for i in range(0, len(xs), n):
        yield xs[i:i + n]


def norm(t):
    t = unicodedata.normalize("NFKD", t or "")
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def paginas(red, host, titulos, tam=50, **p):
    """Une por titulo los bloques de una consulta de propiedades."""
    out = {}
    for lote in lotes(titulos, tam):
        for q in red.wiki(host, titles="|".join(lote), **p):
            for pg in q.get("pages", []):
                d = out.setdefault(pg["title"], {})
                for k, v in pg.items():
                    if isinstance(v, list):
                        d.setdefault(k, []).extend(v)
                    elif isinstance(v, dict):
                        d.setdefault(k, {}).update(v)
                    else:
                        d[k] = v
    return out


def km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


def limpiar_html(t):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", t or "")).strip()


def tiene_foto(pg):
    return any(RASTER.search(i["title"]) and not NO_ES_FOTO.search(i["title"]) for i in pg.get("images", []))


def visitas(pg):
    return sum(v or 0 for v in pg.get("pageviews", {}).values())


def url_editar(cfg, titulo):
    return f"https://{cfg['wiki']}/wiki/{quote(titulo.replace(' ', '_'), safe='()/,:')}?veaction=edit"


def excluido(cfg, titulo, pg):
    n = norm(titulo)
    if n in {norm(x) for x in cfg["excluir_titulos"]}:
        return True
    if any(norm(x) in n for x in cfg["excluir_si_contiene"]):
        return True
    cats = " | ".join(c["title"] for c in pg.get("categories", []))
    if cfg["omitir_personas_vivas"] and "personas vivas" in cats.lower():
        return True
    if cfg.get("omitir_temas") and re.search(cfg["omitir_temas"], f"{titulo} | {cats}", re.I):
        return True
    return "missing" in pg or "disambiguation" in pg.get("pageprops", {})


# ---------- articulos sin foto ----------
def lugares(red, cfg, avisos):
    """Articulos de lugares de cada zona, segun Wikidata."""
    out = {}
    for z in cfg["zonas"]:
        qid = None
        for art in z["articulos"]:
            for q in red.wiki(cfg["wiki"], titles=art, redirects=1, prop="pageprops", ppprop="wikibase_item"):
                for pg in q.get("pages", []):
                    qid = qid or pg.get("pageprops", {}).get("wikibase_item")
            if qid:
                break
        if not qid:
            avisos.append(f"No se encontró la zona «{z['nombre']}» en Wikipedia; revisar config.json")
            continue
        filas = red.sparql(f"""SELECT ?item ?t (SAMPLE(?i) AS ?img) (SAMPLE(?c) AS ?cat) (SAMPLE(?p) AS ?pt) WHERE {{
  ?item wdt:P131* wd:{qid} ; wdt:P17 wd:{cfg['pais']['wikidata']} .
  ?a schema:about ?item ; schema:isPartOf <https://{cfg['wiki']}/> ; schema:name ?t .
  OPTIONAL {{ ?item wdt:P18 ?i }} OPTIONAL {{ ?item wdt:P373 ?c }} OPTIONAL {{ ?item wdt:P625 ?p }}
}} GROUP BY ?item ?t""")
        if not filas:
            avisos.append(f"Wikidata no devolvió artículos para «{z['nombre']}»")
        for f in filas:
            pt = re.match(r"Point\(([-\d.]+) ([-\d.]+)\)", f.get("pt", ""))
            img = f.get("img", "")
            out.setdefault(f["t"], {
                "zona": z["nombre"], "cat": f.get("cat"),
                "p18": unquote(img.rsplit("/", 1)[-1]).replace("_", " ") if img else None,
                "punto": (float(pt[2]), float(pt[1])) if pt else None})
    return out


def detalle_fotos(red, nombres):
    """Descarta lo que no sirve y anade miniatura, autor y licencia."""
    pgs = paginas(red, COMMONS, ["File:" + n for n in nombres], prop="imageinfo|coordinates",
                  iiprop="url|size|mime|extmetadata", iiurlwidth=640, colimit="max",
                  iiextmetadatafilter="Artist|LicenseShortName|ImageDescription")
    por = {norm(t): p for t, p in pgs.items()}
    out = []
    for n in nombres:
        p = por.get(norm("File:" + n))
        if not p or not p.get("imageinfo") or NO_ES_FOTO.search(n):
            continue
        ii, co = p["imageinfo"][0], p.get("coordinates")
        if ii.get("mime") not in ("image/jpeg", "image/png", "image/webp", "image/tiff") or ii.get("width", 0) < 800:
            continue
        m = ii.get("extmetadata", {})
        out.append({"archivo": p["title"].split(":", 1)[1], "mini": ii.get("thumburl", "").split("?")[0],
                    "pagina": ii.get("descriptionurl", ""),
                    "autor": limpiar_html(m.get("Artist", {}).get("value"))[:80],
                    "licencia": m.get("LicenseShortName", {}).get("value", ""),
                    "describe": limpiar_html(m.get("ImageDescription", {}).get("value"))[:200],
                    "punto": (co[0]["lat"], co[0]["lon"]) if co else None})
    return out


def buscar_commons(red, consulta, n=5):
    q = next(red.wiki(COMMONS, list="search", srsearch=consulta, srnamespace=6, srlimit=n, srprop=""))
    return [x["title"].split(":", 1)[1] for x in q.get("search", [])]


def elegir_foto(red, cfg, titulo, lugar):
    """Hasta 3 opciones, de la mas fiable a la menos fiable."""
    base = re.sub(r"\s*\(.*?\)", "", titulo).strip()
    entre = " ".join(re.findall(r"\((.*?)\)", titulo))
    busq = f'"{base}" {entre}'.strip()
    vias = [("propia", buscar_commons(red, f'{busq} deepcat:"{cfg["commons_prioridad"]}"'))]
    if lugar["p18"]:
        vias.append(("wikidata", [lugar["p18"]]))
    if lugar["cat"]:
        q = next(red.wiki(COMMONS, list="categorymembers", cmtitle="Category:" + lugar["cat"],
                          cmtype="file", cmlimit=8))
        vias.append(("categoria", [x["title"].split(":", 1)[1] for x in q.get("categorymembers", [])]))
    if lugar["punto"]:
        q = next(red.wiki(COMMONS, list="geosearch", gscoord="{}|{}".format(*lugar["punto"]),
                          gsradius=150, gsnamespace=6, gslimit=5))
        vias.append(("cerca", [x["title"].split(":", 1)[1] for x in q.get("geosearch", [])]))
    origen = {}
    for via, nombres in vias:
        for n in nombres:
            origen.setdefault(n, via)
    if not origen:
        return []
    opciones = []
    for f in detalle_fotos(red, list(origen)[:20]):
        via = next((v for n, v in origen.items() if norm(n) == norm(f["archivo"])), "cerca")
        d = km(f["punto"], lugar["punto"]) if f["punto"] and lugar["punto"] else None
        if d is not None and d > 10:
            continue  # mismo nombre, otra ciudad
        f["via"], f["segura"] = via, via == "wikidata" or (via != "cerca" and d is not None and d < 2)
        f.pop("punto")
        opciones.append(f)
    opciones.sort(key=lambda f: (f["via"] != "propia", not f["segura"]))
    return opciones[:3]


# ---------- frases sin cita ----------
def patron_cita(cfg):
    n = "|".join(re.escape(x) for x in cfg["plantillas_cita"])
    return re.compile(r"\{\{\s*(?:" + n + r")\s*(?:\|([^{}]*))?\}\}", re.I)


def limpiar_wiki(t):
    t = re.sub(r"<!--.*?-->", "", t, flags=re.S)
    t = re.sub(r"<ref[^>/]*/>", "", t)
    t = re.sub(r"<ref.*?</ref>", "", t, flags=re.S)
    for _ in range(4):
        t = re.sub(r"\{\{[^{}]*\}\}", "", t)
    t = re.sub(r"\[\[(?:Archivo|File|Imagen):[^\[\]]*(?:\[\[[^\]]*\]\][^\[\]]*)*\]\]", "", t, flags=re.I)
    t = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", t)
    t = re.sub(r"\[https?://\S+\s*([^\]]*)\]", r"\1", t)
    return re.sub(r"[ \t\xa0]+", " ", html.unescape(re.sub(r"'{2,}|<[^>]+>", "", t))).strip()


def frases_sin_cita(texto, patron):
    out = []
    for m in patron.finditer(texto):
        arg = (m[1] or "").split("|")[0].strip()
        if len(arg) > 40 and "=" not in arg:
            frase = limpiar_wiki(arg)
        else:
            antes = re.sub(r"^=+.*?=+[ \t]*$", "\n", texto[max(0, m.start() - 4000):m.start()], flags=re.M)
            parrafo = re.split(r"\n\s*\n|\n(?=[=*#|])", antes)[-1]
            previo = limpiar_wiki(parrafo).lstrip("*#:;| ").strip()
            partes = [x for x in re.split(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÑ¿¡«\"])", previo) if x.strip()]
            frase = partes[-1].strip() if partes else ""
        if 30 <= len(frase) <= 450 and not re.search(r"\{\{|\}\}|\[\[|\]\]|==", frase):
            tit = re.findall(r"^=+\s*(.*?)\s*=+\s*$", texto[:m.start()], re.M)
            out.append({"frase": frase, "seccion": limpiar_wiki(tit[-1]) if tit else "Introducción"})
    return out


def candidatos_cita(red, cfg, lug):
    vistos = {}
    for z in [x["nombre"] for x in cfg["zonas"]] + [""]:
        consulta = f'hastemplate:"{cfg["plantillas_cita"][0]}" "{cfg["pais"]["nombre"]}" {z}'.strip()
        q = next(red.wiki(cfg["wiki"], list="search", srsearch=consulta, srnamespace=0, srlimit=100, srprop=""))
        for x in q.get("search", []):
            vistos[x["title"]] = z
    if not vistos:
        return {}
    pgs = paginas(red, cfg["wiki"], vistos, prop="categories|pageprops|pageviews", cllimit="max",
                  ppprop="disambiguation", pvipdays=30)
    tema = re.compile(cfg["pais"]["gentilicio"], re.I)  # el nombre de la zona no basta: hay otras Meridas
    out = {}
    for t, pg in pgs.items():
        cats = " | ".join(c["title"] for c in pg.get("categories", []))
        if not excluido(cfg, t, pg) and (t in lug or tema.search(cats)):
            out[t] = {**pg, "zona": lug.get(t, {}).get("zona") or cfg["pais"]["nombre"]}
    return out


def fuentes(red, cfg, titulo, frase):
    """Trabajos cuyo titulo nombra el tema y algo mas de la frase. Sin coincidencia clara, ninguno."""
    base = norm(re.sub(r"\(.*?\)", "", titulo))
    comunes = set(base.split()) | set(norm(cfg["pais"]["nombre"]).split())
    claves = {w[:7] for w in norm(frase).split() if len(w) > 5 and w not in comunes}
    try:
        d = red.json("https://api.crossref.org/works", {
            "query.bibliographic": f"{titulo} {cfg['pais']['nombre']}", "rows": 15,
            "select": "title,DOI,issued,container-title", "mailto": cfg["contacto"]})
    except ErrorApi:
        return []
    out = []
    for w in d.get("message", {}).get("items", []):
        tit = limpiar_html((w.get("title") or [""])[0])
        propias = {w[:7] for w in norm(tit).split() if len(w) > 5 and w not in comunes}
        if len(base) > 4 and f" {base} " in f" {norm(tit)} " and claves & propias:
            anio = ((w.get("issued", {}).get("date-parts") or [[None]])[0] or [None])[0]
            out.append({"titulo": tit[:180], "url": "https://doi.org/" + w["DOI"], "anio": anio,
                        "medio": (w.get("container-title") or [""])[0][:90]})
    return out[:3]


def busquedas(cfg, titulo):
    t = f'"{re.sub(r"\s*\(.*?\)", "", titulo)}" {cfg["pais"]["nombre"]}'
    return [{"sitio": s, "url": u + urlencode({k: t})} for s, u, k in (
        ("Libros", "https://www.google.com/search?tbm=bks&", "q"),
        ("Académico", "https://scholar.google.com/scholar?", "q"),
        ("SciELO", "https://search.scielo.org/?", "q"),
        ("Prensa", "https://news.google.com/search?hl=es-419&", "q"))]


# ---------- cola de tarjetas ----------
def disponible(estado, cfg, ident, hoy):
    """Una tarjeta esta en cola unos dias y luego descansa."""
    o = estado["ofrecidas"].get(ident)
    if not o:
        return True
    if o.get("hecha"):
        return False
    edad = (hoy - datetime.fromisoformat(o["desde"]).date()).days
    if edad < cfg["dias_en_cola"]:
        return True
    if edad < cfg["dias_en_cola"] + cfg["dias_de_descanso"]:
        return False
    del estado["ofrecidas"][ident]
    return True


def anotar(estado, ident, titulo, hoy, avisos_cita=None):
    estado["ofrecidas"].setdefault(ident, {"titulo": titulo, "desde": hoy.isoformat(), "avisos": avisos_cita})


def cola_fotos(red, cfg, estado, previas, lug, hoy, avisos):
    pgs = paginas(red, cfg["wiki"], lug, prop="images|categories|pageprops|pageviews", imlimit="max",
                  cllimit="max", ppprop="disambiguation", pvipdays=30)
    faltan = {t: p for t, p in pgs.items() if t in lug and not excluido(cfg, t, p) and not tiene_foto(p)}
    orden = sorted(faltan, key=lambda t: -visitas(faltan[t]))
    viejas = {c["id"]: c for c in previas if c["tipo"] == "foto"}
    cola, revisados, seguidos = [], 0, 0
    for t in orden:
        if len(cola) >= cfg["en_cola"]["foto"]:
            break
        ident = f"foto:{faltan[t]['pageid']}"
        if not disponible(estado, cfg, ident, hoy):
            continue
        if ident in viejas:
            cola.append({**viejas[ident], "visitas": visitas(faltan[t])})
            continue
        sin = estado["sin_foto"].get(ident)
        if sin and (hoy - datetime.fromisoformat(sin).date()).days < 60:
            continue
        if revisados >= cfg["articulos_por_corrida"]:
            continue
        revisados += 1
        try:
            op = elegir_foto(red, cfg, t, lug[t])
        except ErrorApi as e:
            seguidos += 1  # un tropiezo se salta; tres seguidos cortan la busqueda
            if seguidos == 3:
                avisos.append(f"Búsqueda de fotos interrumpida: {e}")
                revisados = cfg["articulos_por_corrida"]
            continue
        seguidos = 0
        if not op:
            estado["sin_foto"][ident] = hoy.isoformat()
            continue
        estado["sin_foto"].pop(ident, None)
        anotar(estado, ident, t, hoy)
        cola.append({"id": ident, "tipo": "foto", "titulo": t, "zona": lug[t]["zona"],
                     "visitas": visitas(faltan[t]), "editar": url_editar(cfg, t), "fotos": op})
    # primero lo que tiene fotos propias; dentro de cada grupo, por visitas
    cola.sort(key=lambda c: (c["fotos"][0]["via"] != "propia", -c["visitas"]))
    return cola


def cola_citas(red, cfg, estado, previas, lug, hoy):
    cand, patron = candidatos_cita(red, cfg, lug), patron_cita(cfg)
    viejas = {c["id"]: c for c in previas if c["tipo"] == "cita"}
    orden = [t for t in sorted(cand, key=lambda t: (t not in lug, -visitas(cand[t])))
             if disponible(estado, cfg, f"cita:{cand[t]['pageid']}", hoy)]
    cola = []
    for lote in lotes(orden, 20):
        if len(cola) >= cfg["en_cola"]["cita"]:
            break
        textos = paginas(red, cfg["wiki"], lote, prop="revisions", rvprop="content", rvslots="main")
        for t in lote:
            rev = textos.get(t, {}).get("revisions")
            if not rev or len(cola) >= cfg["en_cola"]["cita"]:
                continue
            fr = frases_sin_cita(rev[0]["slots"]["main"]["content"], patron)
            if not fr:
                continue
            ident = f"cita:{cand[t]['pageid']}"
            fue = viejas.get(ident, {}).get("fuentes") if viejas.get(ident) else None
            total = len(patron.findall(rev[0]["slots"]["main"]["content"]))
            anotar(estado, ident, t, hoy, total)
            cola.append({"id": ident, "tipo": "cita", "titulo": t, "zona": cand[t]["zona"],
                         "visitas": visitas(cand[t]), "editar": url_editar(cfg, t), **fr[0], "total": total,
                         "fuentes": fuentes(red, cfg, t, fr[0]["frase"]) if fue is None else fue, "busquedas": busquedas(cfg, t)})
    return cola


# ---------- comprobacion y metricas ----------
def comprobar(red, cfg, estado, hoy):
    """Lee el historial publico del usuario y confirma que aportes quedaron."""
    contribs = []
    for q in red.wiki(cfg["wiki"], list="usercontribs", ucuser=cfg["usuario"], ucnamespace=0, uclimit="max",
                      ucstart=estado["inicio"] + "T04:00:00Z", ucdir="newer", ucprop="title|timestamp|tags|ids"):
        contribs += q.get("usercontribs", [])
    ultima = {}
    for c in contribs:
        ultima[c["title"]] = max(c["timestamp"][:10], ultima.get(c["title"], ""))
    pend = {i: o for i, o in estado["ofrecidas"].items()
            if not o.get("hecha") and ultima.get(o["titulo"], "") >= o["desde"]}
    if pend:
        tits = {o["titulo"] for o in pend.values()}
        img = paginas(red, cfg["wiki"], tits, prop="images", imlimit="max")
        txt = paginas(red, cfg["wiki"], tits, tam=20, prop="revisions", rvprop="content", rvslots="main")
        patron = patron_cita(cfg)
        for i, o in pend.items():
            if i.startswith("foto:"):
                ok = tiene_foto(img.get(o["titulo"], {}))
            else:
                rev = txt.get(o["titulo"], {}).get("revisions")
                ok = bool(rev) and len(patron.findall(rev[0]["slots"]["main"]["content"])) < (o.get("avisos") or 0)
            if ok:
                o["hecha"] = hoy.isoformat()
    rev = sum("mw-reverted" in c.get("tags", []) for c in contribs)
    u = next(red.wiki(cfg["wiki"], list="users", ususers=cfg["usuario"], usprop="editcount"))["users"][0]
    if "editcount" not in u:
        raise ErrorApi(f"El usuario «{cfg['usuario']}» no existe en {cfg['wiki']}")
    hechas = [i for i, o in estado["ofrecidas"].items() if o.get("hecha")]
    return {"ediciones": u["editcount"], "desde_inicio": len(contribs), "revertidas": rev,
            "fotos_puestas": sum(i.startswith("foto:") for i in hechas),
            "citas_puestas": sum(i.startswith("cita:") for i in hechas)}


def alcance(red, cfg):
    """Fotos de la categoria de la organizacion que se usan en articulos de cualquier Wikipedia."""
    cats, nivel = set(), {cfg["commons_metricas"]}
    for _ in range(5):
        sub = set()
        for c in nivel - cats:
            cats.add(c)
            for q in red.wiki(COMMONS, list="categorymembers", cmtitle="Category:" + c, cmtype="subcat", cmlimit="max"):
                sub |= {x["title"].split(":", 1)[1] for x in q.get("categorymembers", [])}
        nivel = sub
    archivos, usados, arts = set(), set(), set()
    for c in cats:
        for q in red.wiki(COMMONS, generator="categorymembers", gcmtitle="Category:" + c, gcmtype="file",
                          gcmlimit=50, prop="globalusage", gulimit="max", guprop="namespace"):
            for pg in q.get("pages", []):
                archivos.add(pg["title"])
                for g in pg.get("globalusage", []):
                    if str(g.get("ns")) == "0" and g["wiki"].endswith(".wikipedia.org"):
                        usados.add(pg["title"])
                        if g["wiki"] == cfg["wiki"]:
                            arts.add(g["title"].replace("_", " "))
    v = paginas(red, cfg["wiki"], arts, prop="pageviews", pvipdays=30) if arts else {}
    return {"fotos_total": len(archivos), "fotos_en_uso": len(usados), "articulos": len(arts),
            "visitas_30d": sum(visitas(p) for p in v.values())}


# ---------- pagina del dia (se lee dentro de GitHub) ----------
VIAS = {"propia": "Foto de Digitaliza Tu Ciudad", "wikidata": "Foto que ya usa Wikidata para este lugar",
        "categoria": "De la categoría del lugar en Commons", "cerca": "Tomada a menos de 150 m"}


def llano(t):
    """Texto de terceros sin efecto de formato en Markdown ni HTML."""
    return re.sub(r"([\\`*_\[\]<>|#])", r"\\\1", re.sub(r"\s+", " ", str(t or "")))


def pagina_del_dia(cfg, cola, met, avisos, hoy):
    """Tarjetas de hoy; cada dia avanza en la cola para no repetir."""
    dia = []
    for tipo, n in cfg["tarjetas_por_dia"].items():
        cs = [c for c in cola if c["tipo"] == tipo]
        ini = hoy.toordinal() * n % len(cs) if cs else 0
        dia += (cs[ini:] + cs[:ini])[:n]
    out = [f"# Aportes del {hoy:%d/%m/%Y}", ""]
    if not dia:
        out += ["Hoy no hay tarjetas.", ""]
    for i, c in enumerate(dia, 1):
        out += [f"## {i}. {llano(c['titulo'])}", "",
                f"{'Falta una foto' if c['tipo'] == 'foto' else 'Falta una cita'} · {llano(c['zona'])} · {c['visitas']} visitas en 30 días", ""]
        if c["tipo"] == "foto":
            for f in c["fotos"]:
                duda = "" if f["segura"] else " **Comprueba que sea este lugar.**"
                out += [f'<img src="{html.escape(f["mini"])}" width="320" alt="">', "", f"{VIAS[f['via']]}.{duda} [Ver en Commons]({f['pagina']}) · {llano(f['autor'])} · {llano(f['licencia'])}", "",
                        "```", f["archivo"], "```", ""]
        else:
            out += [f"Sección «{llano(c['seccion'])}»:", "", "> " + llano(c["frase"]), ""]
            if c["fuentes"]:
                out += ["Posibles fuentes (confirma que respaldan la frase):", ""]
                out += [f"- [{llano(x['titulo'])}]({x['url']}) {x['anio'] or ''}" for x in c["fuentes"]] + [""]
            out += ["Buscar en: " + " · ".join(f"[{b['sitio']}]({b['url']})" for b in c["busquedas"]), ""]
        out += [f"**[Abrir el editor]({c['editar']})**", ""]
    m = met.get("actual")
    if m:
        out += ["## Métricas", "", "| | |", "|---|---:|", f"| Ediciones en Wikipedia | {m['ediciones']} de {met['meta']} |",
                f"| En artículos desde el inicio, sin revertir | {m['desde_inicio'] - m['revertidas']} de {m['desde_inicio']} |",
                f"| Fotos añadidas | {m['fotos_puestas']} |", f"| Citas añadidas | {m['citas_puestas']} |"]
        if "fotos_en_uso" in m:
            out += [f"| Fotos de CLISI usadas en Wikipedia | {m['fotos_en_uso']} de {m['fotos_total']} |",
                    f"| Visitas en 30 días a artículos con esas fotos | {m['visitas_30d']} |"]
        out.append("")
    if avisos:
        out += ["## Avisos de la corrida", ""] + ["- " + llano(a) for a in avisos] + [""]
    return "\n".join(out + ["Desarrollado por [CLISI](https://clisi.org)."]) + "\n"


# ---------- programa ----------
def leer(nombre, defecto):
    f = DATOS / nombre
    return json.loads(f.read_text("utf-8")) if f.exists() else defecto


def guardar(nombre, d):
    f = DATOS / nombre
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), "utf-8")
    tmp.replace(f)


def correr(red, cfg, ahora=None):
    ahora = ahora or datetime.now(CARACAS)
    hoy, avisos = ahora.date(), []
    estado = leer("estado.json", {"inicio": hoy.isoformat(), "ofrecidas": {}, "sin_foto": {}})
    met = leer("metricas.json", {"semanas": []})
    previas = leer("tarjetas.json", {}).get("tarjetas", [])

    def intenta(nombre, f, si_falla):
        try:
            return f()
        except (ErrorApi, KeyError, IndexError, StopIteration, TypeError, ValueError, AttributeError) as e:
            avisos.append(f"{nombre}: {type(e).__name__} {e}")
            return si_falla

    act = intenta("Comprobación de ediciones", lambda: comprobar(red, cfg, estado, hoy), None)
    lug = intenta("Lista de artículos", lambda: lugares(red, cfg, avisos), {})
    vigentes = lambda tipo: [c for c in previas if c["tipo"] == tipo
                             and not estado["ofrecidas"].get(c["id"], {}).get("hecha")]
    # si algo falla se conserva la cola de ayer, nunca se vacia el panel
    fotos = intenta("Fotos", lambda: cola_fotos(red, cfg, estado, previas, lug, hoy, avisos), None) if lug else None
    citas = intenta("Citas", lambda: cola_citas(red, cfg, estado, previas, lug, hoy), None)
    fotos = vigentes("foto") if fotos is None else fotos
    citas = vigentes("cita") if citas is None else citas

    if act:
        met["actual"] = {**met.get("actual", {}), **act}
        met.setdefault("base", {"fecha": hoy.isoformat(), "ediciones": act["ediciones"]})
    if hoy.weekday() == 0 or "fotos_en_uso" not in met.get("actual", {}):
        al = intenta("Uso de fotos en Commons", lambda: alcance(red, cfg), None)
        if al:
            met["actual"] = {**met.get("actual", {}), **al}
        if act and (not met["semanas"] or met["semanas"][-1]["fecha"] != hoy.isoformat()):
            met["semanas"].append({"fecha": hoy.isoformat(), **met["actual"]})
    met["meta"] = cfg["meta_ediciones"]

    guardar("estado.json", estado)
    guardar("metricas.json", met)
    guardar("tarjetas.json", {
        "generado": ahora.isoformat(timespec="minutes"), "version": VERSION, "nombre": cfg["nombre"],
        "repositorio": cfg.get("repositorio", ""),
        "usuario": cfg["usuario"], "por_dia": cfg["tarjetas_por_dia"], "avisos": avisos,
        "hechas": [i for i, o in estado["ofrecidas"].items() if o.get("hecha")], "tarjetas": fotos + citas})
    (DATOS / "HOY.md").write_text(pagina_del_dia(cfg, fotos + citas, met, avisos, hoy), "utf-8")
    print(f"{cfg['nombre']} {VERSION}: {len(fotos)} tarjetas de foto, {len(citas)} de cita")
    for a in avisos:
        print("AVISO:", a)
    return 1 if not fotos and not citas else 0


if __name__ == "__main__":
    c = json.loads((RAIZ / "config.json").read_text("utf-8"))
    DATOS.mkdir(parents=True, exist_ok=True)
    sys.exit(correr(Red(c["contacto"]), c))
