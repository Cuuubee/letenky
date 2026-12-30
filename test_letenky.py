import sys,datetime as dt; sys.dont_write_bytecode=True
import letenky as L
T=dt.datetime(2027,1,10,tzinfo=dt.timezone.utc); km={"FCO":900,"BKK":8700}
n=lambda c,k="FCO",z="":dict(odkud="PRG",kam=k,tam="2027-02-01",zpet=z,cena=c,prestupy=0,zdroj="Aviasales",odkaz="")
r=L.vyhodnot([n(400)],km,[],T)[0]; assert r["levna"] and r["nova"]       # Praha-Řím 400 Kč
assert not L.vyhodnot([n(700)],km,[],T)[0]["levna"]
assert not L.vyhodnot([n(1500,z="2027-02-06")],km,[],T)[0]["levna"]
r=L.vyhodnot([n(1200,z="2027-02-06")]+[n(3000,z="2027-02-06")]*5,km,[],T)[0]; assert r["levna"] and r["obvykla"]==3000
assert L.vyhodnot([n(11000,"BKK","2027-02-06")],km,[],T)[0]["levna"]
h=lambda c,d:dict(typ="jednosměrná",odkud="PRG",kam="FCO",obvykla="",levna="1",cena=c,stazeno=d)
assert not L.vyhodnot([n(400)],km,[h("410","2027-01-09T00:00Z")],T)[0]["nova"]
assert L.vyhodnot([n(300)],km,[h("410","2027-01-09T00:00Z")],T)[0]["nova"]
assert L.vyhodnot([n(400)],km,[h("410","2026-12-20T00:00Z")],T)[0]["nova"]
assert L.vyhodnot([n(400)],km,[h("410","2027-01-09T22:00Z")],T)[0]["nova"]      # pred 2 h, stale nova
a=lambda c,d:{**h(c,d)}
v=L.sluc([a("500","2027-01-10T01:00Z"),a("300","2026-10-01T00:00Z"),a("450","2027-01-09T01:00Z")],[a(400,"2027-01-10T02:00Z")],T)
assert sorted(float(x["cena"]) for x in v)==[400,450]
z=lambda c,do,m="02":n(c,z=f"2027-{m}-{do:02d}")|{"tam":f"2027-{m}-01"}
r=L.vyhodnot([z(800,5),z(900,8),z(950,8),z(990,5,"03"),z(1500,10)],km,[],T)[0]
assert r["cena"]==800 and sorted(x["cena"] for x in r["dalsi"])==[900,990]
print("tests OK")
