"""Tarjetas de Wikidata: datos que faltan y que se pueden comprobar de un vistazo. Solo lee."""
import re
import bot
import propias as pr

WD = "www.wikidata.org"
QS = "https://quickstatements.toolforge.org/#/v1="
CLASES = {"imagen": "P18", "coordenadas": "P625", "fecha": "P571", "descripcion": "Des"}
SITIO = re.compile(r"(plaza|cerro|pico|museo|teatro|ateneo|catedral|iglesia|capilla|bas[ií]lica|santuario|parque|jard[ií]n|monumento|obelisco|puente|castillo|"
                   r"palacio|casa|quinta|hotel|estadio|universidad|liceo|colegio|biblioteca|herbario|zool[oó]gico|laguna|embalse|r[ií]o|playa|torre|mercado|"
                   r"terminal|estaci[oó]n|avenida|paseo|bulevar|boulevard|hospital|cementerio|maestranza|flor|manto|centro|edificio)\b", re.I)  # un pueblo no se retrata con un local
TIPO_RARO = re.compile(r"wikimedia|desambig|lista|art[ií]culo|concepto|de una|de un\b|clase|entidad|objeto|t[ée]rmino", re.I)
FICHA_FECHA = re.compile(r"^\s*\|\s*(?:fecha[ _]de[ _])?(?:fundaci[oó]n|creaci[oó]n|fecha_fundaci[oó]n)\s*=\s*([^\n]*)", re.I | re.M)


def entidades(red, ids, props="claims|descriptions|sitelinks", idiomas="es"):
    out = {}
    for lote in bot.lotes(ids, 50):
        d = red.json(f"https://{WD}/w/api.php", {"action": "wbgetentities", "format": "json", "ids": "|".join(lote),
                                                 "props": props, "languages": idiomas, "maxlag": 5})
        out.update(d.get("entities", {}))
    return out


def nombres(red, ids):
    """Etiquetas en espanol."""
    return {q: e["labels"]["es"]["value"] for q, e in entidades(red, sorted(ids), "labels").items() if e.get("labels", {}).get("es")}


def elementos(red, cfg, qid):
    """Elementos de una zona con lo que tienen y lo que les falta."""
    filas = red.sparql(f"""SELECT ?item ?l (SAMPLE(?i) AS ?img) (SAMPLE(?c) AS ?cat) (SAMPLE(?p) AS ?pt) (SAMPLE(?n) AS ?art)
 (SAMPLE(?dd) AS ?d) (SAMPLE(?t) AS ?tipo) (SAMPLE(?m) AS ?mun) (SAMPLE(?f) AS ?fecha) WHERE {{
  ?item wdt:P131* wd:{qid} ; wdt:P17 wd:{cfg['pais']['wikidata']} ; rdfs:label ?l . FILTER(LANG(?l) = "es")
  OPTIONAL {{ ?item wdt:P18 ?i }} OPTIONAL {{ ?item wdt:P373 ?c }} OPTIONAL {{ ?item wdt:P625 ?p }}
  OPTIONAL {{ ?item wdt:P31 ?t }} OPTIONAL {{ ?item wdt:P131 ?m }} OPTIONAL {{ ?item wdt:P571 ?f }}
  OPTIONAL {{ ?item schema:description ?dd . FILTER(LANG(?dd) = "es") }}
  OPTIONAL {{ ?a schema:about ?item ; schema:isPartOf <https://{cfg['wiki']}/> ; schema:name ?n }}
}} GROUP BY ?item ?l""")
    out = {}
    for f in filas:
        q = f["item"].rsplit("/", 1)[-1]
        pt = re.match(r"Point\(([-\d.]+) ([-\d.]+)\)", f.get("pt", ""))
        out[q] = {"nombre": f["l"], "img": f.get("img"), "cat": f.get("cat"), "art": f.get("art"), "d": f.get("d"),
                  "punto": (float(pt[2]), float(pt[1])) if pt else None, "fecha": f.get("fecha"),
                  "tipo": f.get("tipo", "").rsplit("/", 1)[-1], "mun": f.get("mun", "").rsplit("/", 1)[-1]}
    return out


def comando(*partes):
    return "|".join(partes)


def enlace_qs(cmd):
    return QS + bot.quote(cmd, safe="")


def donde(lugar):
    l = lugar.strip()
    if re.match(r"(municipio|estado|parroquia)\b", l, re.I):
        return ("en la " if l.lower().startswith("parroquia") else "en el ") + l[0].lower() + l[1:]
    return "en " + l


def descripcion(cfg, tipo, lugar, es_estado=False):
    """«iglesia en Barquisimeto, Venezuela», a partir de lo que ya dice Wikidata."""
    pais = cfg["pais"]["nombre"]
    t = re.sub(rf"\s+(?:de|en) {pais}$", "", tipo.strip())
    t = t if t[:2].isupper() else t[0].lower() + t[1:]
    if es_estado and not re.match("estado", lugar, re.I):
        lugar = "estado " + lugar
    return f"{t} {donde(lugar)}, {pais}"


def fecha_de_ficha(texto):
    """Fecha de fundacion escrita en la ficha del articulo; si es dudosa, nada."""
    m = FICHA_FECHA.search(texto)
    if not m:
        return None
    v = bot.limpiar_wiki(re.sub(r"\{\{\s*fecha\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(\d+)[^}]*\}\}",
                                lambda x: f"{int(x[1])} de {bot.MESES.split('|')[int(x[2]) - 1]} de {x[3]}" if 1 <= int(x[2]) <= 12 else "", m[1]))
    anios = set(re.findall(r"\b(?:1[5-9]\d\d|20[0-2]\d)\b", v))
    if len(anios) != 1 or len(re.findall(rf"\b{next(iter(anios))}\b", re.sub(r"<ref.*?</ref>|\[\[(?:Archivo|File):[^\]]*", "", texto, flags=re.S))) < 2 or re.search(r"siglo|década|hacia|aprox|circa|a\. ?c|\?", v, re.I):
        return None
    a = anios.pop()
    d = re.search(rf"\b(\d{{1,2}}) de ({bot.MESES}) (?:de |del )?{a}\b", v, re.I)
    if d and 1 <= int(d[1]) <= 31:
        mes = bot.MESES.split("|").index(d[2].lower()) + 1
        return f"{int(d[1])} de {d[2].lower()} de {a}", f"+{a}-{mes:02d}-{int(d[1]):02d}T00:00:00Z/11"
    return a, f"+{a}-00-00T00:00:00Z/9"


def tarjeta(q, clase, titulo, zona, valor, cmd, **mas):
    p = CLASES[clase]
    abrir = f"https://{WD}/wiki/Special:SetLabelDescriptionAliases/{q}/es" if clase == "descripcion" else f"https://{WD}/wiki/{q}"
    return {"id": f"dato:{q}-{p}", "tipo": "dato", "clase": clase, "q": q, "titulo": titulo, "zona": zona, "visitas": None,
            "valor": valor, "rapido": enlace_qs(cmd), "editar": abrir, "fotos": [], **mas}


def especies_sin_imagen(red, cfg, fotos):
    """Especies fotografiadas que estan en Wikidata y no tienen imagen."""
    por = pr.binomios(fotos)
    out = {}
    for lote in bot.lotes(sorted(por), 60):
        vals = " ".join('"' + b + '"' for b in lote)
        for f in red.sparql(f"SELECT ?item ?n WHERE {{ VALUES ?n {{ {vals} }} ?item wdt:P225 ?n . FILTER NOT EXISTS {{ ?item wdt:P18 ?i }} }}"):
            out[f["item"].rsplit("/", 1)[-1]] = (f["n"], por[f["n"]])
    return out


def cola_datos(red, cfg, estado, previas, zonas, fotos, hoy):
    """zonas: {nombre: qid}. Mezcla las clases para que el dia no traiga dos iguales."""
    tope, libre = cfg["en_cola"]["dato"], lambda q, c: bot.disponible(estado, cfg, f"dato:{q}-{CLASES[c]}", hoy)
    viejas = {c["id"]: c for c in previas if c["tipo"] == "dato"}
    todos, veces = {}, {}
    for z, qid in zonas.items():
        for q, e in elementos(red, cfg, qid).items():
            if q not in todos and not re.fullmatch(r"Q\d+", e["nombre"]):
                todos[q] = {**e, "zona": z}
                veces[bot.norm(e["nombre"])] = veces.get(bot.norm(e["nombre"]), 0) + 1
    omite = lambda e: any(bot.norm(x) in bot.norm(e["nombre"]) for x in [*cfg["excluir_titulos"], *cfg["excluir_si_contiene"]]) \
        or (cfg.get("omitir_temas") and re.search(cfg["omitir_temas"], e["nombre"], re.I))
    todos = {q: e for q, e in todos.items() if not omite(e)}
    pilas = {c: [] for c in CLASES}

    # 1. fotos propias para elementos sin imagen; un nombre repetido no identifica el lugar
    uno = {e["nombre"]: q for q, e in todos.items() if veces[bot.norm(e["nombre"])] == 1 and not e["img"]}
    cruce, _ = pr.cruzar(cfg, fotos, {n: todos[q] for n, q in uno.items()}, pr.vacias(cfg)) if fotos else ({}, [])
    fuertes = sorted((t for t in cruce if cruce[t][0][0] == -2 and SITIO.match(t)), key=lambda t: (not todos[uno[t]]["art"], t))
    imagenes = [(uno[t], t, todos[uno[t]]["zona"], cruce[t], False) for t in fuertes]
    if fotos:
        imagenes += [(q, n, "Especie", [(-2, 0, x) for x in fs], True) for q, (n, fs) in especies_sin_imagen(red, cfg, fotos).items()]
    for q, t, zona, lista, especie in imagenes:
        if len(pilas["imagen"]) >= tope // 3:
            break
        if not libre(q, "imagen"):
            continue
        v = viejas.get(f"dato:{q}-P18")
        op = v["fotos"] if v else pr.opciones(red, cfg, lista)
        if op:
            pilas["imagen"].append(tarjeta(q, "imagen", t, zona, op[0]["archivo"], "", fotos=[
                {**f, "rapido": enlace_qs(comando(q, "P18", '"' + f["archivo"] + '"'))} for f in op], fuente="Foto de Digitaliza Tu Ciudad"))

    # 2 y 3. coordenadas y fecha que el articulo ya tiene y Wikidata no
    fuente = f"Artículo de Wikipedia en español"
    s143 = ("S143", cfg["wikipedia_qid"])
    gira = lambda xs: xs[hoy.toordinal() * 40 % len(xs):] + xs[:hoy.toordinal() * 40 % len(xs)] if xs else []
    sin_punto = {e["art"]: q for q, e in todos.items() if e["art"] and not e["punto"] and libre(q, "coordenadas")}
    for t, pg in bot.paginas(red, cfg["wiki"], gira(sorted(sin_punto))[:150], prop="coordinates", colimit="max").items() if sin_punto else ():
        co = pg.get("coordinates")
        if co and t in sin_punto and len(pilas["coordenadas"]) < tope // 3:
            q, la, lo = sin_punto[t], round(co[0]["lat"], 5), round(co[0]["lon"], 5)
            pilas["coordenadas"].append(tarjeta(q, "coordenadas", t, todos[q]["zona"], f"{la}, {lo}", comando(q, "P625", f"@{la}/{lo}", *s143),
                mapa=f"https://www.openstreetmap.org/?mlat={la}&mlon={lo}#map=17/{la}/{lo}", fuente=fuente, ver=bot.url_articulo(cfg, t)))
    sin_fecha = {e["art"]: q for q, e in todos.items() if e["art"] and not e["fecha"] and libre(q, "fecha")}
    textos = bot.paginas(red, cfg["wiki"], gira(sorted(sin_fecha))[:120], tam=20, prop="revisions", rvprop="content", rvslots="main") if sin_fecha else {}
    for t, pg in textos.items():
        f = fecha_de_ficha(pg["revisions"][0]["slots"]["main"]["content"]) if pg.get("revisions") else None
        if f and t in sin_fecha and len(pilas["fecha"]) < tope // 3:
            q = sin_fecha[t]
            pilas["fecha"].append(tarjeta(q, "fecha", t, todos[q]["zona"], f[0], comando(q, "P571", f[1], *s143), fuente=fuente, ver=bot.url_articulo(cfg, t)))

    # 4. descripcion en espanol, compuesta con el tipo y el lugar que ya dice Wikidata
    sin_d = sorted((q for q, e in todos.items() if not e["d"] and e["tipo"] and e["mun"] and libre(q, "descripcion")),
                   key=lambda q: (not todos[q]["art"], q[::-1]))[:tope * 2]
    et = nombres(red, {todos[q][k] for q in sin_d for k in ("tipo", "mun")}) if sin_d else {}
    for q in sin_d:
        e = todos[q]
        if len(pilas["descripcion"]) >= tope // 3:
            break
        if e["tipo"] in et and e["mun"] in et and et[e["mun"]] != e["nombre"] and not TIPO_RARO.search(et[e["tipo"]]):
            d = descripcion(cfg, et[e["tipo"]], et[e["mun"]], e["mun"] in zonas.values())
            pilas["descripcion"].append(tarjeta(q, "descripcion", e["nombre"], e["zona"], d, comando(q, "Des", '"' + d + '"'), fuente="El tipo y el lugar que ya figuran en Wikidata"))

    cola = []
    while len(cola) < tope and any(pilas.values()):
        for c in CLASES:
            if pilas[c] and len(cola) < tope:
                cola.append(pilas[c].pop(0))
    for c in cola:
        bot.anotar(estado, c["id"], c["titulo"], hoy)
    return cola


def comprobar_datos(red, cfg, estado, hoy):
    """Confirma los datos que el usuario edito y ya figuran."""
    ult = {}
    for q in red.wiki(WD, list="usercontribs", ucuser=cfg["usuario"], ucnamespace=0, uclimit="max",
                      ucstart=estado["inicio"] + "T04:00:00Z", ucdir="newer", ucprop="title|timestamp"):
        for c in q.get("usercontribs", []):
            ult[c["title"]] = max(c["timestamp"][:10], ult.get(c["title"], ""))
    pend = {i: o for i, o in estado["ofrecidas"].items()
            if i.startswith("dato:") and not o.get("hecha") and ult.get(i[5:].split("-")[0], "") >= o["desde"]}
    ents = entidades(red, sorted({i[5:].split("-")[0] for i in pend}), "claims|descriptions") if pend else {}
    for i, o in pend.items():
        q, p = i[5:].split("-")
        e = ents.get(q, {})
        if (p == "Des" and e.get("descriptions", {}).get("es")) or p in e.get("claims", {}):
            o["hecha"] = hoy.isoformat()
    return len(ult)
