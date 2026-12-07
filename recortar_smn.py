# BARLO · meteo · B4 (06/12/2026, Francisco: "la cita, solo SMN. publica en github")
# Recorta el viento del modelo de 4 km del SMN (WRF determinístico, AWS Open Data, bucket smn-ar-wrf) para el Río de la
# Plata y lo deja en el formato que la app Barlo ya lee para el viento (dos registros, u y v, con su "header": nx, ny, lo1,
# la1, dx, dy, de sur a norte; como los archivos de viento del INUMET). Cada hora del SMN pesa ~37 MB (toda la Argentina);
# recortada, ~54 KB.
# Lo corre GitHub solo (.github/workflows/smn.yml) cada media hora: busca la última corrida del SMN que ya tiene sus primeras
# MINIMO horas y recorta las horas que falten; la deja en la rama "datos" (solo las 2 últimas corridas, para que el
# repositorio no crezca).
# (B4·páginas, Francisco 07/12) antes esperaba la corrida completa (72 h) y corría cada 3 horas: la corrida llegaba a la app
# ≈ 7 h después de su hora y GitHub salteó 5 de las 8 corridas del día; con 12 h de límite en la app, quedaba en INUMET.
# Ahora se publica apenas están las primeras horas y se completa en las vueltas siguientes (la app relee "horas").
#
# Uso:
#   python recortar_smn.py --salida datos/smn              la última corrida (con sus primeras MINIMO horas), lo que falte
#   python recortar_smn.py --salida x --fecha 2026-12-05 --corrida 6 --horas 6 9 12
import argparse
import datetime as dt
import json
import math
import os
import shutil
import sys
import tempfile
import urllib.error
import urllib.request

SMN = 'https://smn-ar-wrf.s3.us-west-2.amazonaws.com/DATA/WRF/DET/{y}/{m:02d}/{d:02d}/{hh:02d}/WRFDETAR_01H_{y}{m:02d}{d:02d}_{hh:02d}_{h:03d}.nc'
CORRIDAS = [0, 6, 12, 18]  # UTC
HORAS = list(range(0, 73))  # [parámetro] de 0 a 72 h, como el viento del INUMET en la app
MINIMO = 12  # [parámetro] (B4·páginas) una corrida se publica cuando ya están sus primeras MINIMO horas
# [parámetros] la caja: del Delta (Zárate) a Punta del Este y de la costa uruguaya a la bahía de Samborombón
SUR, NORTE, OESTE, ESTE = -36.0, -33.8, -59.0, -54.8
PASO = 0.04  # [parámetro] grados (~4,4 km de norte a sur, ~3,7 km de este a oeste): lo mismo que el modelo
DECIMALES = 1  # m/s con un decimal, como el INUMET
GUARDAR = 2  # [parámetro] cuántas corridas quedan publicadas
FUENTE = 'SMN'  # (Francisco 06/12: "la cita, solo SMN")
VERSION = 2  # 2: la tierra en 0 (si cambia, se vuelve a armar la corrida publicada)
# La tierra: el modelo no trae una máscara, pero la humedad del suelo (SMOIS) vale 1,0 sobre el agua (mirado el 06/12 en el
# río, frente a San Fernando, el Mitre y la bahía de Montevideo; en tierra, 0,12 a 0,19). Sobre tierra va u = v = 0, como
# en el INUMET: la app ya entiende eso como tierra y no dibuja flechas ahí.
AGUA_SMOIS = 0.99  # [parámetro]


def pedido(url):
    return urllib.request.Request(url, headers={'User-Agent': 'barlo-meteo/1'})


def existe(url):
    r = pedido(url)
    r.get_method = lambda: 'HEAD'
    try:
        with urllib.request.urlopen(r, timeout=60) as x:
            return x.status == 200
    except urllib.error.HTTPError:
        return False


def bajar(url, archivo, intentos=3):
    for i in range(intentos):
        try:
            with urllib.request.urlopen(pedido(url), timeout=300) as r, open(archivo, 'wb') as f:
                shutil.copyfileobj(r, f, 1 << 20)
            return True
        except Exception as e:
            if i == intentos - 1:
                print('  no se pudo bajar', url, '·', e)
    return False


def url_hora(c, h):
    return SMN.format(y=c.year, m=c.month, d=c.day, hh=c.hour, h=h)


def ultima_disponible(ahora):
    """(B4·páginas) La corrida más nueva que ya tiene publicada su hora MINIMO (mira las de los últimos 2 días)."""
    base = ahora.replace(minute=0, second=0, microsecond=0)
    for k in range(0, 49):
        c = base - dt.timedelta(hours=k)
        if c.hour in CORRIDAS and existe(url_hora(c, MINIMO)):
            return c
    return None


def avisar_cambio():
    """(B4·páginas) Para la tarea de GitHub: hubo algo nuevo para publicar (si no, no se publica)."""
    salida = os.environ.get('GITHUB_OUTPUT')
    if salida:
        with open(salida, 'a', encoding='utf-8') as x:
            x.write('cambio=true\n')


def nombre(c):
    return '%04d%02d%02d_%02d' % (c.year, c.month, c.day, c.hour)


class Recorte:
    """Para cada punto de la grilla regular, el punto del modelo más cercano (se calcula una vez)."""

    def __init__(self, lat, lon, paso):
        import numpy as np
        self.nx = int(round((ESTE - OESTE) / paso)) + 1
        self.ny = int(round((NORTE - SUR) / paso)) + 1
        self.paso = paso
        m = 0.1
        sel = (lat >= SUR - m) & (lat <= NORTE + m) & (lon >= OESTE - m) & (lon <= ESTE + m)
        jj, ii = np.nonzero(sel)
        la, lo = lat[jj, ii].astype('f8'), lon[jj, ii].astype('f8')
        coslat = math.cos(math.radians((SUR + NORTE) / 2))
        self.idx = []
        for fila in range(self.ny):  # de sur a norte (scanMode 64)
            y = SUR + fila * paso
            for col in range(self.nx):
                x = OESTE + col * paso
                k = int(np.argmin((la - y) ** 2 + ((lo - x) * coslat) ** 2))
                self.idx.append((int(jj[k]), int(ii[k])))

    def header(self, n, c, h):
        return {'parameterNumberName': n, 'refTime': c.strftime('%Y-%m-%dT%H:%M:%SZ'), 'forecastTime': h, 'scanMode': 64,
                'nx': self.nx, 'ny': self.ny, 'lo1': round(OESTE + 360, 6), 'la1': SUR, 'lo2': round(ESTE + 360, 6), 'la2': NORTE,
                'dx': self.paso, 'dy': self.paso, 'fuente': FUENTE}


def recortar(archivo, rec, c, h, paso):
    import h5py
    with h5py.File(archivo, 'r') as f:
        if rec[0] is None:
            rec[0] = Recorte(f['lat'][:], f['lon'][:], paso)
        dv, mv, sm = f['dirViento10'][0], f['magViento10'][0], f['SMOIS'][0]
        u, v = [], []
        for j, i in rec[0].idx:
            if float(sm[j, i]) < AGUA_SMOIS:
                u.append(0)
                v.append(0)
                continue
            d, m = math.radians(float(dv[j, i])), float(mv[j, i])  # de dónde viene, m/s
            u.append(round(-m * math.sin(d), DECIMALES))
            v.append(round(-m * math.cos(d), DECIMALES))
    return [{'header': rec[0].header('u-component of wind', c, h), 'data': u},
            {'header': rec[0].header('v-component of wind', c, h), 'data': v}]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--salida', required=True, help='carpeta de los archivos (en GitHub: la rama datos, carpeta smn)')
    ap.add_argument('--fecha', help='AAAA-MM-DD de la corrida (UTC); sin esto, la última disponible')
    ap.add_argument('--corrida', type=int, default=6)
    ap.add_argument('--horas', type=int, nargs='*')
    ap.add_argument('--paso', type=float, default=PASO)
    a = ap.parse_args()
    os.makedirs(a.salida, exist_ok=True)
    if a.fecha:
        f = dt.date.fromisoformat(a.fecha)
        c = dt.datetime(f.year, f.month, f.day, a.corrida, tzinfo=dt.timezone.utc)
    else:
        c = ultima_disponible(dt.datetime.now(dt.timezone.utc))
        if c is None:
            print('no hay ninguna corrida del SMN con sus primeras %d horas en los últimos 2 días' % MINIMO)
            return 0
    indice = os.path.join(a.salida, 'ultima.json')
    previo = {}
    if os.path.exists(indice):
        with open(indice, encoding='utf-8') as x:
            previo = json.load(x)
    # (B4·páginas) la misma corrida ya publicada en parte: quedan sus horas y se bajan las que faltan
    misma = not a.fecha and previo.get('corrida') == nombre(c) and previo.get('version') == VERSION
    ya = [h for h in previo.get('horas', []) if misma and os.path.exists(os.path.join(a.salida, '%s_%03d_wind.json' % (nombre(c), h)))]
    horas = a.horas or HORAS
    if misma and all(h in ya for h in horas):
        print('la corrida %s ya está publicada entera' % nombre(c))
        return 0
    rec, hechas, nuevas = [None], list(ya), 0
    for h in horas:
        if h in ya:
            continue
        nc = os.path.join(tempfile.gettempdir(), 'barlo_smn_%s_%03d.nc' % (nombre(c), h))
        if not a.fecha and not existe(url_hora(c, h)):
            break  # (B4·páginas) el SMN publica las horas en orden: las que siguen todavía no están
        if not bajar(url_hora(c, h), nc):
            continue
        try:
            datos = recortar(nc, rec, c, h, a.paso)
        finally:
            try:
                os.remove(nc)
            except OSError:
                pass
        with open(os.path.join(a.salida, '%s_%03d_wind.json' % (nombre(c), h)), 'w', encoding='utf-8') as x:
            json.dump(datos, x, separators=(',', ':'))
        hechas.append(h)
        nuevas += 1
    hechas.sort()
    if not hechas:
        print('no se pudo recortar ninguna hora de %s' % nombre(c))
        return 1
    if not nuevas:
        print('la corrida %s: ninguna hora nueva todavía (%d publicadas)' % (nombre(c), len(hechas)))
        return 0
    # las corridas que quedan: esta y las anteriores, hasta GUARDAR
    corridas = [nombre(c)] + [x for x in previo.get('corridas', []) if x != nombre(c)]
    corridas = corridas[:GUARDAR]
    for arch in os.listdir(a.salida):
        if arch.endswith('_wind.json') and arch[:11] not in corridas:
            os.remove(os.path.join(a.salida, arch))
    caja = {'sur': SUR, 'norte': NORTE, 'oeste': OESTE, 'este': ESTE, 'paso': a.paso}
    with open(indice, 'w', encoding='utf-8') as x:
        json.dump({'fuente': FUENTE, 'version': VERSION, 'corrida': nombre(c), 'horas': hechas, 'corridas': corridas, 'caja': caja,
                   'armado': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}, x, ensure_ascii=False, indent=1)
    print('corrida %s: %d horas nuevas, %d en total, en %s' % (nombre(c), nuevas, len(hechas), a.salida))
    avisar_cambio()
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
