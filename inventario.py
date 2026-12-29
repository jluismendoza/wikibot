#!/usr/bin/env python3
"""Censo de las fotos propias en Commons: que datos trae cada una para ubicarla. Solo lee."""
import json, sys
import bot


def recorrer(red, raiz, niveles=5):
    """Categorias de la raiz hacia abajo -> archivos de cada una."""
    vistas, nivel, archivos = set(), {raiz}, {}
    for _ in range(niveles):
        sub = set()
        for c in sorted(nivel - vistas):
            vistas.add(c)
            for q in red.wiki(bot.COMMONS, list="categorymembers", cmtitle="Category:" + c, cmtype="subcat|file", cmlimit="max"):
                for x in q.get("categorymembers", []):
                    n = x["title"].split(":", 1)[1]
                    if x["ns"] == 14:
                        sub.add(n)
                    else:
                        archivos.setdefault(n, c)
        nivel = sub
    return vistas, archivos


def datos(red, archivos):
    """Datos de cada foto; archivos: nombre -> categoria de origen."""
    pgs = bot.paginas(red, bot.COMMONS, ["File:" + a for a in sorted(archivos)], prop="coordinates|categories|imageinfo|globalusage",
                      colimit="max", coprimary="all", cllimit="max", clshow="!hidden", iiprop="extmetadata|mime|size|timestamp|user",
                      iiextmetadatafilter="ImageDescription|GPSLatitude|GPSLongitude|DateTimeOriginal", gulimit="max", guprop="namespace")
    out = {}
    for t, p in pgs.items():
        ii = (p.get("imageinfo") or [{}])[0]
        m, co = ii.get("extmetadata", {}), p.get("coordinates")
        n = t.split(":", 1)[1]
        punto = [co[0]["lat"], co[0]["lon"]] if co else None
        if not punto and m.get("GPSLatitude"):
            try:
                punto = [float(m["GPSLatitude"]["value"]), float(m["GPSLongitude"]["value"])]
            except (KeyError, ValueError):
                pass
        out[n] = {"punto": punto, "de": archivos.get(n, ""), "ancho": ii.get("width", 0), "mime": ii.get("mime", ""),
                  "cats": sorted({c["title"].split(":", 1)[1] for c in p.get("categories", [])}),
                  "texto": bot.limpiar_html(m.get("ImageDescription", {}).get("value"))[:300], "sube": ii.get("user", ""),
                  "usada": any(str(g.get("ns")) == "0" and g["wiki"].endswith(".wikipedia.org") for g in p.get("globalusage", []))}
    return out


def inventario(red, cfg):
    cats, archivos = recorrer(red, cfg["commons_prioridad"])
    return {"categorias": sorted(cats), "fotos": datos(red, archivos)}


if __name__ == "__main__":
    cfg = json.loads((bot.RAIZ / "config.json").read_text("utf-8"))
    d = inventario(bot.Red(cfg["contacto"]), cfg)
    bot.guardar("inventario.json", d)
    print(len(d["categorias"]), "categorias,", len(d["fotos"]), "fotos")
