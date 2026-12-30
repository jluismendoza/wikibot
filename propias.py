"""Cruza las fotos propias de Commons con articulos que ganarian con ellas. Solo lee."""
import hashlib, re
import bot
import inventario as inv

BINOMIO = re.compile(r"\b([A-Z][a-z]{3,} [a-z]{5,})\b")
NO_MUESTRA = re.compile(r"frasco|disecci|muestra de|encargado|colecci[oó]n de|pieles", re.I)  # no se ve la especie
DE_MUSEO = re.compile(r"disecad|taxidermi|museo de zoolog", re.I)  # sirve solo si no hay otra foto


def binomios(fotos):
    """Nombre cientifico -> fotos donde se ve la especie."""
    por = {}
    for n, f in fotos.items():
        if f["ancho"] < 800 or f["mime"] not in ("image/jpeg", "image/png") or NO_MUESTRA.search(f["texto"]):
            continue
        for b in {m for t in (f["texto"], *f["cats"]) for m in BINOMIO.findall(t)}:
            por.setdefault(b, []).append(n)
    return por


def vacias(cfg):
    """Palabras que no dicen que lugar es."""
    v = "digitaliza digitalizate digitalza tu ciudad ciudad venezuela foto fotos fotografia urbana evento clisi estado edo img dsc wikisendero " \
        "wikimedia small projects liberada como parte del esfuerzo de el la los las en desde y a por una un vista tomada jpg jpeg png " \
        "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre"
    for e in cfg["ediciones"]:
        v += " " + bot.norm(e)
    for z in cfg["zonas"]:
        v += " " + bot.norm(z["nombre"])
    return set(v.split()) | set(bot.norm(" ".join(cfg.get("palabras_vacias", []))).split())


def informa(texto, vac):
    pegadas = tuple(w for w in vac if len(w) > 5)
    out = []
    for w in bot.norm(texto).split():
        if w in vac or not re.search("[a-z]{3}", w) or re.search(r"\d", w):
            continue
        r = w
        for p in sorted(pegadas, key=len, reverse=True):  # «DigitalizaNaguanagua012»
            r = r.replace(p, "")
        if len(r) > 2:
            out.append(w)
    return out


def leer_inventario(red, cfg, hoy, editadas):
    """Censo completo los lunes; a diario solo se releen las fotos recien editadas."""
    d = bot.leer("inventario.json", {})
    if not d.get("fotos") or (hoy.weekday() == 0 and d.get("fecha") != hoy.isoformat()):
        d = inv.inventario(red, cfg)
        d["fecha"] = hoy.isoformat()
    elif editadas & d["fotos"].keys():
        d["fotos"].update(inv.datos(red, {n: d["fotos"][n]["de"] for n in editadas & d["fotos"].keys()}))
    bot.guardar("inventario.json", d)
    return d["fotos"]


def coincide(titulo, lugar, foto, texto):
    """2 = nombra el lugar o esta en su categoria; 1 = solo cercania; 0 = nada."""
    d = bot.km(foto["punto"], lugar["punto"]) if foto["punto"] and lugar["punto"] else None
    if d is not None and d > 10:
        return 0
    if lugar["cat"] and lugar["cat"].replace("_", " ") in foto["cats"]:
        return 2
    base = bot.norm(re.sub(r"\(.*?\)", "", titulo))
    entre = bot.norm(" ".join(re.findall(r"\((.*?)\)", titulo)))
    if len(base) > 6 and f" {base} " in f" {texto} ":
        generico = base in ("plaza bolivar", "avenida bolivar", "santa rosa", "san jose", "la catedral")
        return 1 if generico and not (entre and entre in texto) else 2
    return 1 if d is not None and d < 0.15 else 0


def cruzar(cfg, fotos, lug, vac):
    """articulo -> fotos, de la mas a la menos especifica."""
    out, sin = {}, []
    ciudades = {" ".join(bot.norm(e).split()[1:-1]) for e in cfg["ediciones"]}
    for n, f in fotos.items():
        if f["ancho"] < 800 or f["mime"] not in ("image/jpeg", "image/png"):
            continue
        zona = cfg["ediciones"].get(f["de"])
        texto = bot.norm(" | ".join([n.rsplit(".", 1)[0], f["texto"], *f["cats"]]))
        for e in cfg["ediciones"]:  # el nombre del evento no ubica la foto
            texto = texto.replace(bot.norm(e), " ").replace(bot.norm(e).replace("digitaliza", "wikisendero"), " ")
        texto = " ".join(texto.split())
        alguna = False
        for t, l in lug.items():
            if zona and l["zona"] != zona:
                continue
            g = coincide(t, l, f, texto)
            if g == 2 and bot.norm(t) in ciudades:
                g = 1  # nombra la ciudad, no un sitio
            if g:
                alguna = True
                extra = [w for w in informa(n + " " + f["texto"], vac) if w not in bot.norm(t).split()]
                out.setdefault(t, []).append((-g, len(extra), n))
        if not alguna and not informa(n.rsplit(".", 1)[0] + " " + f["texto"], vac) \
                and not [c for c in f["cats"] if informa(c.replace("Photographs taken by", ""), vac) and not re.search("Terán|WikiSendero|Copa", c)]:
            sin.append(n)
    return {t: sorted(v) for t, v in out.items()}, sin


def taxones(red, cfg, fotos):
    """Especies nombradas en la descripcion que tienen articulo."""
    por, out = binomios(fotos), {}
    for lote in bot.lotes(sorted(por), 50):
        va, bien = {}, set()
        for q in red.wiki(cfg["wiki"], titles="|".join(lote), redirects=1, prop="templates", tllimit="max",
                          tltemplates="Plantilla:Ficha de taxón"):
            for r in q.get("redirects", []):
                va[r["from"]] = r["to"]
            bien |= {p["title"] for p in q.get("pages", []) if p.get("templates")}
        for b in lote:
            t = va.get(b, b)
            if t in bien:
                out.setdefault(t, set()).update((-2, 0, n) for n in por[b])
    return {t: sorted(v) for t, v in out.items()}


def opciones(red, cfg, lista):
    """Hasta tres fotos distintas entre si: evita tomas casi iguales."""
    elegidas, series = [], set()
    for g, _, n in lista:
        serie = bot.norm(re.sub(r"\(?\d+\)?", "", n))
        if len(lista) > 6 and serie in series and len(elegidas) < len(lista) // 2:
            paso = max(1, len(lista) // 3)
            if lista.index((g, _, n)) % paso:
                continue
        series.add(serie)
        elegidas.append((g, n))
        if len(elegidas) == 3:
            break
    det = {f["archivo"]: f for f in bot.detalle_fotos(red, [n for _, n in elegidas])}
    out = []
    for g, n in elegidas:
        f = det.get(n)
        if f:
            f.pop("punto", None)
            out.append({**f, "via": "propia", "segura": g == -2})
    return out


def cola_propias(red, cfg, estado, previas, lug, paginas, fotos, hoy):
    vac = vacias(cfg)
    cruce, sin = cruzar(cfg, fotos, lug, vac)
    tax = taxones(red, cfg, fotos)
    fich = {**{t: paginas[t] for t in cruce if t in paginas}, **(bot.fichas(red, cfg, tax) if tax else {})}
    cruce.update(tax)
    nombres = {bot.norm(n) for n in fotos}
    viejas = {c["id"]: c for c in previas if c["tipo"] == "propia"}
    cand = []
    for t, pg in fich.items():
        ya = bot.fotos_en(pg)
        if bot.excluido(cfg, t, pg) or len(ya) > cfg["max_fotos_en_articulo"] or any(bot.norm(x) in nombres for x in ya):
            continue
        if t in tax and ya:  # un ejemplar disecado no mejora un articulo que ya tiene foto
            cruce[t] = [x for x in cruce[t] if not DE_MUSEO.search(fotos[x[2]]["texto"])]
            if not cruce[t]:
                continue
        if bot.disponible(estado, cfg, f"propia:{pg['pageid']}", hoy):
            cand.append((len(ya) > 0, cruce[t][0][0], -bot.visitas(pg), t, len(ya)))
    cola = []
    for _, _, v, t, n in sorted(cand)[:cfg["en_cola"]["propia"]]:
        ident = f"propia:{fich[t]['pageid']}"
        op = viejas[ident]["fotos"] if ident in viejas else opciones(red, cfg, cruce[t])
        if not op:
            continue
        bot.anotar(estado, ident, t, hoy)
        cola.append({"id": ident, "tipo": "propia", "titulo": t, "zona": lug.get(t, {}).get("zona") or "Especie", "visitas": -v,
                     "editar": bot.url_editar(cfg, t), "fotos": op, "tiene": n, "hay": len(cruce[t])})
    return cola, sin


def cola_lugares(red, cfg, estado, previas, fotos, sin, hoy):
    """Fotos sin datos: que las reconozca una persona."""
    ident = lambda n: "lugar:" + hashlib.md5(n.encode()).hexdigest()[:12]
    viejas = {c["id"]: c for c in previas if c["tipo"] == "lugar"}
    libres = [n for n in sorted(sin, key=ident) if bot.disponible(estado, cfg, ident(n), hoy)][:cfg["en_cola"]["lugar"]]
    nuevas = [n for n in libres if ident(n) not in viejas]
    det = {f["archivo"]: f for f in bot.detalle_fotos(red, nuevas)} if nuevas else {}
    cola = []
    for n in libres:
        i = ident(n)
        f = viejas[i]["fotos"][0] if i in viejas else det.get(n)
        if not f:
            continue
        f.pop("punto", None)
        bot.anotar(estado, i, n, hoy)
        p = fotos[n]["punto"]
        cola.append({"id": i, "tipo": "lugar", "titulo": fotos[n]["de"], "zona": cfg["ediciones"].get(fotos[n]["de"], ""), "visitas": None,
                     "editar": "https://commons.wikimedia.org/w/index.php?action=edit&title=" + bot.quote("File:" + n.replace(" ", "_")),
                     "mapa": f"https://www.openstreetmap.org/?mlat={p[0]}&mlon={p[1]}#map=18/{p[0]}/{p[1]}" if p else None,
                     "fotos": [{**f, "via": "propia", "segura": True}]})
    return cola
