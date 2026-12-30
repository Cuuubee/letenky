// Vyrobí web/mapa.json: obrysy států v Mercatorově projekci, klíč je dvoupísmenný kód státu.
// npm i world-atlas@2 topojson-client@3 topojson-simplify@3 i18n-iso-countries@7 && node mapa.mjs výstup.json
// Data: Natural Earth (volné dílo).
import fs from 'fs'
import {createRequire} from 'module'
const need = createRequire(process.cwd() + '/')
const {feature} = need('topojson-client'), {presimplify, simplify} = need('topojson-simplify'), iso = need('i18n-iso-countries')
const topo = simplify(presimplify(JSON.parse(fs.readFileSync(need.resolve('world-atlas/countries-50m.json')))), 0.012)
const S = 2000   // šířka světa; stejný vzorec má web/index.html
const X = lon => (lon + 180) / 360 * S
const Y = lat => S / 2 - S / (2 * Math.PI) * Math.log(Math.tan(Math.PI / 4 + Math.max(-60, Math.min(82, lat)) * Math.PI / 360))
const ven = {}
for (const f of feature(topo, topo.objects.countries).features) {
  if (f.properties.name === 'Antarctica' || !f.geometry) continue
  const kod = iso.numericToAlpha2(f.id) || (f.properties.name === 'Kosovo' ? 'XK' : '_' + f.properties.name)
  const casti = f.geometry.type === 'Polygon' ? [f.geometry.coordinates] : f.geometry.coordinates
  let d = ''
  for (const ring of casti.flat()) {
    const b = ring.map(([a, c]) => [Math.round(X(a) * 10), Math.round(Y(c) * 10)]).filter((p, i, v) => !i || p[0] !== v[i - 1][0] || p[1] !== v[i - 1][1])
    if (b.length < 4) continue
    const cislo = n => String(n / 10)
    d += 'M' + cislo(b[0][0]) + ',' + cislo(b[0][1]) + 'l' + b.slice(1, -1).map((p, i) => cislo(p[0] - b[i][0]) + ',' + cislo(p[1] - b[i][1])).join(' ') + 'z'
  }
  if (d) ven[kod] = (ven[kod] || '') + d
}
fs.writeFileSync(process.argv[2], '{\n' + Object.entries(ven).map(([k, v]) => JSON.stringify(k) + ':' + JSON.stringify(v)).join(',\n') + '\n}\n')
