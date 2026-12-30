#!/usr/bin/env python3
"""Ke každému cíli v letenky.json stáhne jednu fotku z Wikimedia Commons.

Použití: python3 fotky.py letenky.json složka_s_fotkami
Fotka se vybírá z Wikidat (obrázek města), jinak z anglické Wikipedie.
Vlastní volba: doplň RUCNE, smaž starou fotku i její záznam v zdroje.json.
"""
import html, json, re, sys, time, unicodedata, urllib.error, urllib.parse, urllib.request
from pathlib import Path

SIRKA = 500          # šířka, kterou Wikimedia nabízí předpřipravenou
NAJEDNOU = 25        # kolik nových cílů nejvýš zpracovat v jednom běhu
RUCNE = {            # "rome-it": "Název souboru na Commons.jpg"
    "new-york-us": "Lower Manhattan from Jersey City July 2014 002.jpg",
}
SPATNE = re.compile(r"flag|coat|logo|map|locat|montage|collage|seal|wappen|museum|\.svg$|\.png$|\.gif$|\.tiff?$", re.I)


class Dost(Exception):
    """Wikimedia chce delší pauzu, zbytek počká na příští běh."""


def otevri(url):
    for pokus in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "letenky-fotky/1.0 (personal flight page)"})
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503) or pokus == 3:
                raise
            cekej = e.headers.get("Retry-After") or ""
            cekej = int(cekej) if cekej.isdigit() else 5 * (pokus + 1)
            if cekej > 30:      # moc dlouho, zkusí to příští běh
                raise Dost(f"pauza {cekej} s: {url.split('/')[2]}")
            time.sleep(cekej)


def api(server, **p):
    time.sleep(1)
    return json.loads(otevri(f"https://{server}/w/api.php?" + urllib.parse.urlencode({**p, "format": "json"})))


def klic(mesto, zeme):
    m = unicodedata.normalize("NFD", mesto).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", m).strip("-") + "-" + zeme.lower()


def z_wikidat(kody):
    """Kód letiště -> [(město, soubor)] pro města, kterým letiště slouží. Jedním dotazem pro všechna."""
    hodnoty = " ".join(f'"{k}"' for k in kody if re.fullmatch(r"[A-Z0-9]{3}", k))
    dotaz = ("SELECT ?kod ?jmeno ?foto WHERE { VALUES ?kod { " + hodnoty + " } ?l wdt:P238 ?kod; wdt:P931 ?m. "
             '?m wdt:P18 ?foto; rdfs:label ?jmeno. FILTER(LANG(?jmeno)="en") }')
    d = json.loads(otevri("https://query.wikidata.org/sparql?" + urllib.parse.urlencode({"query": dotaz, "format": "json"})))
    r = {}
    for x in d["results"]["bindings"]:
        soubor = urllib.parse.unquote(x["foto"]["value"].rsplit("/", 1)[1])
        r.setdefault(x["kod"]["value"], []).append((x["jmeno"]["value"].lower(), soubor))
    return r


def z_wikipedie(mesto, stat):
    for nazev in (f"{mesto}, {stat}", mesto):
        d = api("en.wikipedia.org", action="query", redirects=1, titles=nazev, prop="pageimages|images",
                piprop="name", imlimit=60)
        for s in d["query"]["pages"].values():
            if "missing" not in s:
                f = [s["pageimage"]] if s.get("pageimage") else []
                f += [i["title"].split(":", 1)[1] for i in s.get("images", [])]
                if f:
                    return f
    return []


def popis(soubory):
    """Údaje o souborech z Commons ve stejném pořadí."""
    d = api("commons.wikimedia.org", action="query", titles="|".join("File:" + s for s in soubory[:40]),
            prop="imageinfo", iiprop="url|size|mime|extmetadata", iiurlwidth=SIRKA)
    jmena = {n["to"]: n["from"] for n in d["query"].get("normalized", [])}
    podle = {jmena.get(s["title"], s["title"]).split(":", 1)[1].replace("_", " "): s["imageinfo"][0]
             for s in d["query"].get("pages", {}).values() if s.get("imageinfo")}
    return [(s, podle[s.replace("_", " ")]) for s in soubory if s.replace("_", " ") in podle]


def najdi(n, k, mesta):
    if k in RUCNE:
        return popis([RUCNE[k]])[0]
    for zdroj in (lambda: [f for j, f in mesta.get(n["kam"], []) if j == n["mesto_en"].lower()], lambda: z_wikipedie(n["mesto_en"], n["stat_en"])):
        f = [s for s in zdroj() if not SPATNE.search(s)]
        for s, i in popis(f) if f else []:
            if i["mime"] == "image/jpeg" and i["width"] >= 1.2 * i["height"] and i["width"] < 3 * i["height"] and i["width"] >= 800:
                return s, i
    return None


def main():
    nabidky, slozka = json.load(open(sys.argv[1], encoding="utf-8")), Path(sys.argv[2])
    slozka.mkdir(parents=True, exist_ok=True)
    seznam = slozka / "zdroje.json"
    zdroje = json.loads(seznam.read_text(encoding="utf-8")) if seznam.exists() else {}
    chybi = {}
    for n in nabidky:
        chybi.setdefault(klic(n["mesto_en"], n["zeme"]), n)
    chybi = {k: n for k, n in chybi.items() if k not in zdroje}
    if not chybi:
        return
    try:
        mesta = z_wikidat([n["kam"] for n in chybi.values()])
    except Exception as e:
        print("Wikidata nejdou:", e)
        mesta = {}
    for k, n in list(chybi.items())[:NAJEDNOU]:
        try:
            v = najdi(n, k, mesta)
            if v:
                s, i = v
                (slozka / f"{k}.jpg").write_bytes(otevri(i["thumburl"]))
                m = i["extmetadata"]
                cisty = lambda x: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", m.get(x, {}).get("value", "")))).strip()
                v = {"mesto": n["mesto"], "autor": cisty("Artist")[:120] or "neuveden",
                     "licence": cisty("LicenseShortName"), "odkaz": i["descriptionurl"]}
            zdroje[k] = v
            print(k, "->", v and v["odkaz"], flush=True)
            seznam.write_text(json.dumps(zdroje, ensure_ascii=False, indent=0, sort_keys=True) + "\n", encoding="utf-8")
            time.sleep(4)           # ohleduplně k Wikimedii
        except Dost as e:
            print("Končím,", e)
            break
        except Exception as e:      # příště se zkusí znovu
            print(k, "chyba:", type(e).__name__, e, flush=True)


if __name__ == "__main__":
    main()
