# Levné letenky

Každou hodinu hledá opravdu levné letenky z Prahy, Brna, Pardubic, Vídně a Bratislavy a zveřejní je na GitHub Pages.

- `letenky.py`: hlídač. Letiště, délka pobytu a cenové limity (`STROPY`) jsou nahoře v souboru.
- `web/index.html`: stránka s přehledem.
- `web/mapa.json`: obrysy států pro mapku, vyrábí je `nastroje/mapa.mjs` z dat Natural Earth.
- `fotky.py`: ke každému novému cíli stáhne jednu fotku z Wikimedia Commons do `web/foto`, autoři jsou v `zdroje.json`.
- `.github/workflows/hlidac.yml`: hodinové spouštění. Ručně: Actions, Hlídač letenek, Run workflow.

Potřebuje secret `TRAVELPAYOUTS_TOKEN` a v nastavení Pages zdroj **GitHub Actions**.
Ceny mohou být několik dní staré, před nákupem je vždy ověř u prodejce.
