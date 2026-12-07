# Barlo · meteo

El viento pronosticado para el Río de la Plata, recortado para la app Barlo.

**Fuente: SMN** (Servicio Meteorológico Nacional, Argentina): modelo WRF determinístico de 4 km, publicado como datos abiertos en AWS (`smn-ar-wrf`).

## Qué hay

- `recortar_smn.py`: baja cada hora de la última corrida del SMN (0 a 72 h), recorta la caja del Río de la Plata (−36,0 a −33,8 de latitud, −59,0 a −54,8 de longitud), la pasa a una grilla regular de 0,04° (106 × 56 puntos) y la guarda como JSON. Cada hora pesa unos 54 KB; el archivo original del SMN, unos 37 MB.
- `.github/workflows/smn.yml`: GitHub lo corre solo cada media hora (a los 23 y 53 minutos). El SMN publica 4 corridas por día (00, 06, 12 y 18 UTC), en menos de 3 h. La corrida se publica apenas están sus primeras 12 horas y se completa en las vueltas siguientes; si no hay horas nuevas, no se publica nada.

## Lo publicado: la rama `datos`

- `smn/ultima.json`: la última corrida (`corrida`, `horas`, `corridas` publicadas, `caja`, `armado`).
- `smn/AAAAMMDD_HH_hhh_wind.json`: el viento de la hora `hhh` de la corrida `AAAAMMDD_HH` (UTC). Son dos registros, `u` y `v` en m/s, de sur a norte y de oeste a este, con su `header` (`nx`, `ny`, `lo1`, `la1`, `dx`, `dy`).

La rama `datos` se reescribe en cada corrida y guarda solo las 2 últimas.
