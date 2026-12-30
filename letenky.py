#!/usr/bin/env python3
"""Hlídač opravdu levných letenek z Prahy, Brna, Pardubic, Vídně a Bratislavy -> textový soubor, ceny v Kč.

Zdroje: Aviasales Data API (proměnná TRAVELPAYOUTS_TOKEN, povinná)
a Ryanair (neoficiální, bez klíče).
Použití: python3 letenky.py [výstupní_složka]
"""
import csv, datetime as dt, json, math, os, statistics, sys, time, urllib.parse, urllib.request
from collections import defaultdict
from pathlib import Path

LETISTE = {"PRG": "Praha", "VIE": "Vídeň", "BTS": "Bratislava", "BRQ": "Brno", "PED": "Pardubice"}
MESICU = 5              # kolik měsíců odletů prohledat
NOCI = (3, 14)          # délka pobytu u zpátečních
MAX_PRESTUPU = 2
# Do jaké ceny je letenka opravdu levná: (vzdálenost do km, zpáteční Kč). Jednosměrná = polovina.
STROPY = [(700, 800), (1500, 1000), (2500, 1700), (4000, 2700), (6500, 6000), (9000, 12000), (math.inf, 14000)]
POD_OBVYKLOU = 0.5      # levná je i letenka za polovinu obvyklé ceny...
REZERVA = 1.3           # ...pokud strop nepřekročí o víc než 30 %
MIN_VZORKU = 5          # z kolika cen se počítá obvyklá cena
KLID_DNI = 7            # stejnou nabídku znovu neoznačuj jako novou
NOVA_HODIN = 20         # jak dlouho má nabídka štítek "nové"
HISTORIE_DNI = 60       # jak starou historii uchovávat
API = "https://api.travelpayouts.com"
RYANAIR = "https://services-api.ryanair.com/farfnd/v4/"
CESKY = {"Rome": "Řím", "Milan": "Milán", "Venice": "Benátky", "Naples": "Neapol", "Turin": "Turín", "Florence": "Florencie",
    "Catania": "Katánie", "Krakow": "Krakov", "Warsaw": "Varšava", "Gdansk": "Gdaňsk", "Budapest": "Budapešť", "London": "Londýn",
    "Paris": "Paříž", "Brussels": "Brusel", "Copenhagen": "Kodaň", "Athens": "Atény", "Thessaloniki": "Soluň", "Sofia": "Sofie",
    "Bucharest": "Bukurešť", "Belgrade": "Bělehrad", "Lisbon": "Lisabon", "Malaga": "Málaga", "Larnaca": "Larnaka",
    "Chisinau": "Kišiněv", "Yerevan": "Jerevan", "Geneva": "Ženeva", "Cologne": "Kolín nad Rýnem", "Hamburg": "Hamburk",
    "Marrakech": "Marrákeš", "Cairo": "Káhira", "Sharm el Sheikh": "Šarm aš-Šajch", "Dubai": "Dubaj", "Abu Dhabi": "Abú Dhabí",
    "Bishkek": "Biškek", "Tashkent": "Taškent", "New Delhi": "Nové Dillí", "Mumbai": "Bombaj", "Singapore": "Singapur",
    "Tokyo": "Tokio", "Osaka": "Ósaka", "Seoul": "Soul", "Beijing": "Peking", "Shanghai": "Šanghaj", "Hong Kong": "Hongkong",
    "Taipei": "Tchaj-pej", "Colombo": "Kolombo", "Male": "Male", "Lviv": "Lvov", "Kiev": "Kyjev", "Tallinn": "Tallin"}
POLE = ["stazeno", "typ", "odkud", "kam", "tam", "zpet", "cena", "obvykla", "levna", "nova", "zdroj"]


def stahni(url, params, hlavicky=None):
    req = urllib.request.Request(url + "?" + urllib.parse.urlencode(params),
        headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json", **(hlavicky or {})})
    for pokus in range(3):   # krátké výpadky sítě zkus znovu
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                return json.load(r)
        except OSError as e:
            if pokus == 2 or getattr(e, "code", 500) < 500:
                raise
            time.sleep(2 + 3 * pokus)


def pocet_noci(tam, zpet):
    return (dt.date.fromisoformat(zpet) - dt.date.fromisoformat(tam)).days


def mista(token):
    """Kód letiště -> (název, vzdálenost z Prahy v km)."""
    def cti(co):
        return stahni(f"{API}/data/en/{co}.json", {}, {"X-Access-Token": token})
    zeme = {z["code"]: z["name"] for z in cti("countries")}
    mesta = {m["code"]: m["name"] for m in cti("cities")}
    vysledek = {}
    for l in cti("airports"):
        c = l.get("coordinates")
        if not c:
            continue
        a, b = math.radians(50.1), math.radians(c["lat"])
        x = math.sin(a) * math.sin(b) + math.cos(a) * math.cos(b) * math.cos(math.radians(c["lon"] - 14.26))
        anglicky = mesta.get(l["city_code"]) or l["name"] or l["code"]
        nazev = CESKY.get(anglicky, anglicky)
        vysledek[l["code"]] = (f'{nazev} ({l["code"]}), {zeme.get(l["country_code"], l["country_code"])}',
                               6371 * math.acos(max(-1, min(1, x))), nazev, l["country_code"], anglicky,
                               [round(c["lat"], 2), round(c["lon"], 2)])
    return vysledek


def aerolinky(token):
    """Kód aerolinky -> název."""
    data = stahni(f"{API}/data/en/airlines.json", {}, {"X-Access-Token": token})
    return {a["code"]: a["name"] or a["code"] for a in data}


def aviasales(odkud, zpatecni, dnes, token):
    for m in range(MESICU):
        r, mes = divmod(dnes.year * 12 + dnes.month - 1 + m, 12)
        data = stahni(API + "/aviasales/v3/prices_for_dates", {
            "origin": odkud, "departure_at": f"{r}-{mes + 1:02d}", "one_way": str(not zpatecni).lower(),
            "currency": "czk", "market": "cz", "sorting": "price", "limit": 1000}, {"X-Access-Token": token})
        if not data.get("success"):
            raise RuntimeError(data.get("error"))
        for f in data["data"]:
            tam, zpet = f["departure_at"][:10], (f.get("return_at") or "")[:10]
            if bool(zpet) != zpatecni or (zpet and not NOCI[0] <= pocet_noci(tam, zpet) <= NOCI[1]):
                continue
            prestupy = max(f.get("transfers", 0), f.get("return_transfers", 0))
            if prestupy <= MAX_PRESTUPU:
                yield dict(odkud=odkud, kam=f["destination_airport"], tam=tam, zpet=zpet, cena=float(f["price"]),
                           prestupy=prestupy, zdroj="Aviasales", aerolinka=f["airline"], odkaz="https://www.aviasales.com" + f["link"])


def ryanair(odkud, zpatecni, dnes):
    # Ryanair vrátí nejvýš 16 tras na dotaz, proto hledáme po měsíčních oknech.
    for m in range(MESICU):
        od = dnes + dt.timedelta(days=1 + 30 * m)
        do = od + dt.timedelta(days=29)
        p = {"departureAirportIataCode": odkud, "currency": "CZK", "limit": 16,
             "outboundDepartureDateFrom": od, "outboundDepartureDateTo": do}
        if zpatecni:
            p |= {"inboundDepartureDateFrom": od + dt.timedelta(days=NOCI[0]),
                  "inboundDepartureDateTo": do + dt.timedelta(days=NOCI[1]),
                  "durationFrom": NOCI[0], "durationTo": NOCI[1]}
        for f in stahni(RYANAIR + ("roundTripFares" if zpatecni else "oneWayFares"), p)["fares"]:
            kam, tam = f["outbound"]["arrivalAirport"]["iataCode"], f["outbound"]["departureDate"][:10]
            zpet = f["inbound"]["departureDate"][:10] if zpatecni else ""
            q = {"adults": 1, "teens": 0, "children": 0, "infants": 0, "dateOut": tam, "dateIn": zpet, "isReturn": str(zpatecni).lower(),
                 "originIata": odkud, "destinationIata": kam}
            yield dict(odkud=odkud, kam=kam, tam=tam, zpet=zpet, cena=float(f["summary"]["price"]["value"]),
                       prestupy=0, zdroj="Ryanair", aerolinka="FR",
                       odkaz="https://www.ryanair.com/cz/cs/trip/flights/select?" + urllib.parse.urlencode(q))
        time.sleep(0.5)


def strop(km, zpatecni):
    return next(c for limit, c in STROPY if km < limit) / (1 if zpatecni else 2)


def je_levna(cena, obvykla, limit):
    return cena <= limit or bool(obvykla and cena <= POD_OBVYKLOU * obvykla and cena <= REZERVA * limit)


def vyhodnot(nabidky, km, historie, ted):
    """Nejlevnější nabídka na trasu, doplněná o obvyklou cenu, příznak levná a nová."""
    trasy = defaultdict(list)
    for n in nabidky:
        trasy["zpáteční" if n["zpet"] else "jednosměrná", n["odkud"], n["kam"]].append(n)
    drive = defaultdict(list)
    for h in historie:
        drive[h["typ"], h["odkud"], h["kam"]].append(h)
    od, do = (f"{ted - d:%Y-%m-%dT%H:%MZ}" for d in (dt.timedelta(days=KLID_DNI), dt.timedelta(hours=NOVA_HODIN)))
    vysledek = []
    for k, ns in trasy.items():
        if k[2] not in km:
            continue
        n = min(ns, key=lambda n: n["cena"])
        ceny = [x["cena"] for x in ns if x["zdroj"] == "Aviasales"]
        mediany = [float(h["obvykla"]) for h in drive[k] if h["obvykla"]]
        if len(ceny) >= MIN_VZORKU:
            mediany.append(statistics.median(ceny))
        obvykla = round(statistics.median(mediany)) if mediany else ""
        limit = strop(km[k[2]], bool(n["zpet"]))
        levna = je_levna(n["cena"], obvykla, limit)
        # Další levné termíny téže trasy: nejlevnější pro každý měsíc a délku pobytu, ať má filtr z čeho vybírat.
        dalsi = {}
        for x in ns:
            d = (x["tam"][:7], pocet_noci(x["tam"], x["zpet"]) if x["zpet"] else 0)
            if je_levna(x["cena"], obvykla, limit) and (d not in dalsi or x["cena"] < dalsi[d]["cena"]):
                dalsi[d] = x
        uz_byla = any(h["levna"] == "1" and od <= h["stazeno"] <= do and n["cena"] > 0.9 * float(h["cena"]) for h in drive[k])
        vysledek.append({**n, "typ": k[0], "stazeno": f"{ted:%Y-%m-%dT%H:%MZ}", "cena": round(n["cena"]),
                         "obvykla": obvykla, "levna": int(levna), "nova": int(levna and not uz_byla),
                         "dalsi": [{**x, "cena": round(x["cena"]), "nova": 0} for x in dalsi.values() if x is not n]})
    return sorted(vysledek, key=lambda n: n["cena"])


def sluc(historie, trasy, ted):
    """Na trasu a den nech jeden záznam s nejnižší cenou, staré dny zahoď."""
    od = f"{ted - dt.timedelta(days=HISTORIE_DNI):%Y-%m-%dT%H:%MZ}"
    dny = {}
    for h in [*historie, *trasy]:
        k = (h["stazeno"][:10], h["typ"], h["odkud"], h["kam"])
        if h["stazeno"] >= od and (k not in dny or float(h["cena"]) < float(dny[k]["cena"])):
            dny[k] = h
    return list(dny.values())


def kc(x):
    return f"{x:,.0f} Kč".replace(",", " ")


def main():
    slozka = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    slozka.mkdir(parents=True, exist_ok=True)
    token = os.environ.get("TRAVELPAYOUTS_TOKEN") or sys.exit("Chybí proměnná TRAVELPAYOUTS_TOKEN.")
    ted = dt.datetime.now(dt.timezone.utc)
    info, firmy = mista(token), aerolinky(token)
    firmy |= {k: "Wizz Air" for k in ("W4", "W6", "W9")}   # sesterské firmy pod jednou značkou
    vse, chyby = [], []
    for kod in LETISTE:
        for zpatecni in (True, False):
            for jmeno, fn in (("Aviasales", lambda: aviasales(kod, zpatecni, ted.date(), token)),
                              ("Ryanair", lambda: ryanair(kod, zpatecni, ted.date()))):
                try:
                    vse += list(fn())
                except Exception as e:
                    chyby.append(f"{jmeno} {kod}: {type(e).__name__}: {e}")
    if not vse:
        sys.exit("Žádné ceny, výpis neměním.\n" + "\n".join(chyby))

    soubor = slozka / "historie.csv"
    historie = list(csv.DictReader(soubor.open(encoding="utf-8", newline=""))) if soubor.exists() else []
    trasy = vyhodnot(vse, {k: v[1] for k, v in info.items()}, historie, ted)
    levne = [n for n in trasy if n["levna"]]

    radky = ["OPRAVDU LEVNÉ LETENKY z Prahy, Brna, Pardubic, Vídně a Bratislavy", f"Staženo {ted:%d.%m.%Y %H:%M} UTC",
             "Cenu před nákupem ověř na odkazu, může být několik dní stará. Zavazadla v ní nemusí být."]
    for typ in ("zpáteční", "jednosměrná"):
        radky += ["", f"=== {typ.upper()} ==="]
        for n in [n for n in levne if n["typ"] == typ]:
            let = "přímý" if not n["prestupy"] else f'přestupy: {n["prestupy"]}'
            termin = n["tam"] + (f' až {n["zpet"]} ({pocet_noci(n["tam"], n["zpet"])} nocí)' if n["zpet"] else "")
            obv = f', obvykle asi {kc(n["obvykla"])}' if n["obvykla"] else ""
            radky += [f'{"NOVÉ " if n["nova"] else ""}{kc(n["cena"])}{obv}: {LETISTE[n["odkud"]]} - {info[n["kam"]][0]}, '
                      f'{termin}, {let}, {firmy.get(n["aerolinka"], n["aerolinka"])}, {n["zdroj"]}', f'    {n["odkaz"]}']
        if radky[-1].startswith("==="):
            radky.append("Dnes nic.")
    if chyby:
        radky += ["", "Nepodařilo se stáhnout:"] + chyby
    (slozka / "letenky.txt").write_text("\n".join(radky) + "\n", encoding="utf-8")

    # Data pro webovou stránku: jeden záznam na řádek.
    web = [{**n, **d} for n in levne for d in ({}, *n["dalsi"])]
    web = [{**{k: n[k] for k in ("stazeno", "typ", "odkud", "kam", "tam", "zpet", "cena", "obvykla", "nova", "prestupy",
                                 "zdroj", "odkaz")}, "aerolinka": firmy.get(n["aerolinka"], n["aerolinka"]),
            "mesto": info[n["kam"]][2], "zeme": info[n["kam"]][3], "mesto_en": info[n["kam"]][4], "misto": info[n["kam"]][5],
            "stat_en": info[n["kam"]][0].rsplit(", ", 1)[1]} for n in web]
    (slozka / "letenky.json").write_text(
        "[\n" + ",\n".join(json.dumps(z, ensure_ascii=False) for z in web) + "\n]\n", encoding="utf-8")

    with soubor.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, POLE, extrasaction="ignore")
        w.writeheader()
        w.writerows(sluc(historie, trasy, ted))
    print(f"Prohledáno tras: {len(trasy)}, levných: {len(levne)}, nových: {sum(n['nova'] for n in levne)}, chyb: {len(chyby)}")
    print("\n".join(chyby))


if __name__ == "__main__":
    main()
