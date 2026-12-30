"""Articulos que faltan: traducciones cortas y temas con fuentes. Propone; nunca redacta."""
import re
import bot
import datos
import propias as pr

MANTENIMIENTO = re.compile(r"\{\{\s*(?:multiple issues|unreferenced|more citations|refimprove|notability|advert|coi\b|primary sources|one source|"
                           r"original research|no footnotes|hoax|afd|proposed deletion|sem fontes|mais notas|senza fonti|sans source|à sourcer|P\||F\|)", re.I)
SOBRAN = re.compile(r"referencia|enlaces? externo|véase|vease|notas|bibliograf|fuentes|galer|citas", re.I)
IDIOMAS = {"en": "inglés", "pt": "portugués", "it": "italiano", "fr": "francés", "ca": "catalán"}


def borrados(red, cfg, titulo):
    """True si el titulo existe, fue borrado o esta protegido en la Wikipedia de destino."""
    pg = next(red.wiki(cfg["wiki"], titles=titulo, prop="info", inprop="protection"))["pages"][0]
    if "missing" not in pg or pg.get("protection"):
        return True
    return bool(next(red.wiki(cfg["wiki"], list="logevents", letype="delete", letitle=titulo, lelimit=1)).get("logevents"))


def referencias(texto):
    """Cuantas referencias distintas y de cuantos sitios."""
    refs = re.findall(r"<ref(?:\s[^>/]*)?>(.*?)</ref>", texto, re.S)
    sitios = {re.sub(r"^www\.", "", s.lower()) for r in refs for s in re.findall(r"https?://([^/\s|\]}]+)", r)}
    return len(refs), len(sitios - {"web.archive.org", "archive.org", "archive.today", "archive.is"})


def faltantes(red, cfg, idioma):
    """Temas del pais con articulo en otro idioma y no en este."""
    p = cfg["pais"]["wikidata"]
    return red.sparql(f"""SELECT DISTINCT ?item ?t ?n WHERE {{
  {{ ?item wdt:P17 wd:{p} }} UNION {{ ?item wdt:P27 wd:{p} ; wdt:P570 ?m }}
  ?a schema:about ?item ; schema:isPartOf <https://{idioma}.wikipedia.org/> ; schema:name ?t .
  ?item wikibase:sitelinks ?n .
  FILTER NOT EXISTS {{ ?b schema:about ?item ; schema:isPartOf <https://{cfg['wiki']}/> }}
}} ORDER BY DESC(?n) LIMIT 1200""")


def cola_traducciones(red, cfg, estado, previas, hoy, avisos):
    tope, r = cfg["en_cola"]["traduccion"], cfg["traduccion"]
    vale = lambda i: bot.disponible(estado, cfg, i, hoy)
    cola = [c for c in previas if c["tipo"] == "traduccion" and vale(c["id"])][:tope]
    if len(cola) >= max(2, tope // 2):
        return cola
    omite = re.compile(cfg["omitir_temas_idiomas"], re.I)
    tengo, cand = {c["id"] for c in cola}, []
    for idioma in r["idiomas"]:
        try:
            filas = faltantes(red, cfg, idioma)
        except bot.ErrorApi as e:
            avisos.append(f"Traducciones desde el {IDIOMAS[idioma]}: {e}")
            continue
        por = {f["t"]: (f["item"].rsplit("/", 1)[-1], int(f["n"])) for f in filas
               if not re.search(r"\b\d{4}\b|^(?:list|lista|liste|llista|index|timeline)\b|:", f["t"], re.I) and not omite.search(f["t"])}
        por = {t: v for t, v in por.items() if f"traduccion:{v[0]}" not in tengo and vale(f"traduccion:{v[0]}") and f"traduccion:{v[0]}" not in estado.get("no_sirven", {})}
        host, revisados = f"{idioma}.wikipedia.org", 0
        info = bot.paginas(red, host, por, prop="info|categories|pageprops", cllimit="max", ppprop="disambiguation")
        bien = [t for t, p in info.items() if t in por and r["min_bytes"] <= p.get("length", 0) <= r["max_bytes"] and "disambiguation" not in p.get("pageprops", {})
                and not re.search("living people|pessoas vivas|personnes vivantes|persones vives|viventi", " ".join(c["title"] for c in p.get("categories", [])), re.I)
                and not omite.search(" ".join(c["title"] for c in p.get("categories", [])))]
        bien.sort(key=lambda t: -por[t][1])
        solo = {}  # lo compartido con otros paises (paralelos, idiomas, organismos) no es un tema del pais
        for q, e in datos.entidades(red, [por[t][0] for t in bien[:300]], "claims").items():
            paises = [c["mainsnak"].get("datavalue", {}).get("value", {}).get("id") for c in e.get("claims", {}).get("P17", [])]
            solo[q] = not paises or set(paises) == {cfg["pais"]["wikidata"]}
        bien = [t for t in bien[:300] if solo.get(por[t][0])]
        textos = bot.paginas(red, host, bien[:80], tam=20, prop="revisions", rvprop="content", rvslots="main") if bien else {}
        for t in bien[:80]:
            rev = textos.get(t, {}).get("revisions")
            tx = rev[0]["slots"]["main"]["content"] if rev else ""
            n, sitios = referencias(tx)
            pal = len(re.sub(r"^[=*|{}!].*$", "", bot.limpiar_wiki(tx), flags=re.M).split())
            if n >= 3 and sitios >= 3 and r["min_palabras"] <= pal <= r["max_palabras"] and not MANTENIMIENTO.search(tx):
                cand.append((-por[t][1], pal, idioma, t, por[t][0], n, sitios))
    vistos = set()
    cand.sort()
    et = datos.nombres(red, {c[4] for c in cand[:40]}) if cand else {}
    for s, pal, idioma, t, q, n, sitios in cand[:40]:
        if len(cola) >= tope:
            break
        if q in vistos:
            continue
        vistos.add(q)
        destino, i = et.get(q, t), f"traduccion:{q}"
        if any(bot.norm(x) in bot.norm(destino) for x in [*cfg["excluir_titulos"], *cfg["excluir_si_contiene"]]) or borrados(red, cfg, destino):
            estado.setdefault("no_sirven", {})[i] = hoy.isoformat()
            continue
        bot.anotar(estado, i, destino, hoy)
        cola.append({"id": i, "tipo": "traduccion", "q": q, "titulo": destino, "zona": "Desde el " + IDIOMAS[idioma], "visitas": None,
                     "original": t, "palabras": pal, "refs": n, "idiomas": -s, "fotos": [],
                     "ver": f"https://{idioma}.wikipedia.org/wiki/{bot.quote(t.replace(' ', '_'))}",
                     "editar": f"https://{cfg['wiki']}/wiki/Special:ContentTranslation?" + bot.urlencode({"page": t, "from": idioma, "to": cfg["wiki"].split(".")[0], "targettitle": destino})})
    return cola


def trabajos(red, cfg, nombre, minimo):
    """Publicaciones que llevan el tema en el titulo, de dos medios como minimo; y cuantas hay."""
    d = red.json("https://api.crossref.org/works", {"query.bibliographic": f'{nombre}', "rows": 60,
                                                    "select": "title,DOI,issued,container-title,type", "mailto": cfg["contacto"]})
    base, medios, vistos, out = bot.norm(nombre), set(), set(), []
    for w in d.get("message", {}).get("items", []):
        tit, medio = bot.limpiar_html((w.get("title") or [""])[0]), (w.get("container-title") or [""])[0]
        if f" {base} " not in f" {bot.norm(tit)} " or not medio or bot.norm(tit) in vistos or w.get("type") in ("component", "dataset", "peer-review"):
            continue
        medios.add(bot.norm(medio))
        vistos.add(bot.norm(tit))
        anio = ((w.get("issued", {}).get("date-parts") or [[None]])[0] or [None])[0]
        out.append({"titulo": tit[:180], "url": "https://doi.org/" + w["DOI"], "anio": anio, "medio": medio[:90]})
    return (out[:6] if len(out) >= minimo and len(medios) > 1 else []), len(out)


def estructura(red, cfg, modelos):
    """Secciones que mas repiten los articulos publicados sobre temas parecidos."""
    veces, lugar, n = {}, {}, 0
    for pg in bot.paginas(red, cfg["wiki"], modelos[:12], tam=12, prop="revisions", rvprop="content", rvslots="main").values():
        if not pg.get("revisions"):
            continue
        n += 1
        tits = [bot.limpiar_wiki(x) for x in re.findall(r"^==\s*([^=].*?)\s*==\s*$", pg["revisions"][0]["slots"]["main"]["content"], re.M)]
        for k, x in enumerate(dict.fromkeys(x for x in tits if x and not SOBRAN.search(x))):
            veces[x] = veces.get(x, 0) + 1
            lugar.setdefault(x, []).append(k)
    fijas = sorted((x for x in veces if veces[x] >= 2), key=lambda x: (-veces[x], x))[:6]
    return ["Introducción"] + sorted(fijas, key=lambda x: sum(lugar[x]) / len(lugar[x])) + ["Referencias"] if len(fijas) > 1 else []


def cola_articulos(red, cfg, estado, previas, zonas, fotos, hoy):
    tope, vale = cfg["en_cola"]["articulo"], lambda i: bot.disponible(estado, cfg, i, hoy)
    cola = [c for c in previas if c["tipo"] == "articulo" and vale(c["id"])][:tope]
    if cola and hoy.weekday():
        return cola
    if len(cola) >= tope:
        return cola
    tengo, malos = {c["id"] for c in cola}, estado.setdefault("no_sirven", {})
    cand = []  # (elemento, nombre, zona, clase, fotos)
    por = pr.binomios(fotos) if fotos else {}
    con = set(pr.taxones(red, cfg, fotos)) if fotos else set()
    for lote in bot.lotes(sorted(por), 60):
        vals = " ".join('"' + b + '"' for b in lote)
        for f in red.sparql(f"""SELECT ?item ?n WHERE {{ VALUES ?n {{ {vals} }} ?item wdt:P225 ?n ; wdt:P105 wd:Q7432 .
  FILTER NOT EXISTS {{ ?b schema:about ?item ; schema:isPartOf <https://{cfg['wiki']}/> }} }}"""):
            cand.append((f["item"].rsplit("/", 1)[-1], f["n"], "Especie", "", por[f["n"]]))
    pais = cfg["pais"]["wikidata"]
    for f in red.sparql(f"""SELECT ?item ?n ?k WHERE {{ ?item wdt:P183 wd:{pais} ; wdt:P225 ?n ; wdt:P105 wd:Q7432 ; wikibase:sitelinks ?k .
  FILTER NOT EXISTS {{ ?b schema:about ?item ; schema:isPartOf <https://{cfg['wiki']}/> }} }} ORDER BY DESC(?k) LIMIT 80"""):
        cand.append((f["item"].rsplit("/", 1)[-1], f["n"], f"Especie endémica de {cfg['pais']['nombre']}", "", []))
    for z, qid in zonas.items():
        tipos = " ".join("wd:" + t for t in cfg["articulo"]["tipos"])
        for f in red.sparql(f"""SELECT ?item ?l (SAMPLE(?t) AS ?tipo) WHERE {{ ?item wdt:P131* wd:{qid} ; wdt:P17 wd:{cfg['pais']['wikidata']} ; rdfs:label ?l ; wdt:P31 ?t .
  FILTER(LANG(?l) = "es") {{ ?item wdt:P1435 ?h }} UNION {{ VALUES ?g {{ {tipos} }} ?t wdt:P279* ?g }}
  FILTER NOT EXISTS {{ ?b schema:about ?item ; schema:isPartOf <https://{cfg['wiki']}/> }} }} GROUP BY ?item ?l LIMIT 60"""):
            cand.append((f["item"].rsplit("/", 1)[-1], f["l"], z, f["tipo"].rsplit("/", 1)[-1], []))
    vistos = 0
    for q, n, z, tipo, fs in cand:
        i = f"articulo:{q}"
        if len(cola) >= tope or vistos >= cfg["articulo"]["por_corrida"]:
            break
        if i in tengo or i in malos or not vale(i) or bot.excluido(cfg, n, {}):
            continue
        vistos += 1
        fue, hay = trabajos(red, cfg, n, cfg["articulo"]["min_fuentes"])
        if not fue or borrados(red, cfg, n):
            malos[i] = f"{hoy.isoformat()} {n}: " + ("ya existe o fue borrado" if fue else f"{hay} fuentes")
            continue
        if not tipo:
            modelos = sorted(con)
        else:
            modelos = [f["t"] for f in red.sparql(f"""SELECT DISTINCT ?t WHERE {{ ?x wdt:P31 wd:{tipo} ; wdt:P17 wd:{cfg['pais']['wikidata']} .
  ?a schema:about ?x ; schema:isPartOf <https://{cfg['wiki']}/> ; schema:name ?t }} LIMIT 12""")]
        bot.anotar(estado, i, n, hoy)
        cola.append({"id": i, "tipo": "articulo", "q": q, "titulo": n, "zona": z, "visitas": None, "fuentes": fue,
                     "secciones": estructura(red, cfg, modelos) if modelos else [], "fotos": pr.opciones(red, cfg, [(-2, 0, x) for x in fs]) if fs else [],
                     "ver": f"https://{datos.WD}/wiki/{q}",
                     "editar": f"https://{cfg['wiki']}/w/index.php?action=edit&title=" + bot.quote(f"Usuario:{cfg['usuario']}/{n}")})
    return cola


def comprobar_nuevos(red, cfg, estado, ultima, hoy):
    """Un articulo cuenta cuando existe, lo edito el usuario y Wikidata lo enlaza o lleva el titulo propuesto."""
    pend = {i: o for i, o in estado["ofrecidas"].items() if i.startswith(("traduccion:", "articulo:")) and not o.get("hecha")}
    if not pend or not ultima:
        return
    ents = datos.entidades(red, sorted({i.split(":")[1] for i in pend}), "sitelinks")
    sitio = cfg["wiki"].split(".")[0] + "wiki"
    for i, o in pend.items():
        t = ents.get(i.split(":")[1], {}).get("sitelinks", {}).get(sitio, {}).get("title")
        if ultima.get(t, "") >= o["desde"] or ultima.get(o["titulo"], "") >= o["desde"]:
            o["hecha"] = hoy.isoformat()
