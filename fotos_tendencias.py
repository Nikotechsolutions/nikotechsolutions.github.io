#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
fotos_tendencias.py - Baja las fotos de los "Gadgets en tendencia" y las deja listas para la tienda:
cuadradas (640 x 640), formato .webp, en la carpeta img/ con el nombre que la tienda espera (t-2001.webp ...).

USO (en la terminal de Codespaces, en la carpeta del sitio, con LISTA_FOTOS_TENDENCIAS.csv al lado):
    pip install pillow requests
    python fotos_tendencias.py --limite 12          # prueba con 12 fotos
    python fotos_tendencias.py                      # todas (339); se puede interrumpir y repetir: salta las que ya están
    python fotos_tendencias.py --ids 2001,2050      # solo esas
    python fotos_tendencias.py --forzar --ids 2001  # rehacer una

Qué hace:
  - Descarga cada foto desde el enlace de la lista.
  - La centra en un cuadrado sin recortarla ni deformarla; el relleno toma el color del borde de la foto (o blanco).
  - Guarda img/t-XXXX.webp y crea hojas de revisión en revision_tendencias/ (para mirar muchas fotos de un vistazo).
  - Anota en revision_tendencias/fotos_log.csv qué pasó con cada una (ok, ya estaba, error, foto muy pequeña).
Después:  git add img   git commit -m "Fotos de gadgets"   git push     (NO subas la carpeta revision_tendencias).
"""
import argparse, csv, io, os, statistics, sys, time
from pathlib import Path

try:
    import requests
    from PIL import Image, ImageDraw, ImageOps
except ImportError:
    sys.exit('Falta instalar librerías. Ejecuta:  pip install pillow requests')

LADO = 640
MARGEN = 0.04
UA = {'User-Agent': 'Mozilla/5.0 (compatible; NikotechFotos/1.0)'}


def color_borde(im):
    """Color típico del borde de la foto; si el borde no es parejo, blanco."""
    w, h = im.size
    px = []
    for k in range(0, w, max(1, w // 24)):
        px += [im.getpixel((k, 0)), im.getpixel((k, h - 1))]
    for k in range(0, h, max(1, h // 24)):
        px += [im.getpixel((0, k)), im.getpixel((w - 1, k))]
    canales = [[p[c] for p in px] for c in range(3)]
    med = tuple(int(statistics.median(c)) for c in canales)
    dev = max(statistics.pstdev(c) for c in canales)
    return med if dev < 22 else (255, 255, 255)


def cuadrar(im):
    im = ImageOps.exif_transpose(im)
    if im.mode in ('RGBA', 'LA', 'P'):
        im = im.convert('RGBA')
        fondo = Image.new('RGBA', im.size, (255, 255, 255, 255))
        fondo.alpha_composite(im)
        im = fondo
    im = im.convert('RGB')
    w, h = im.size
    esc = (LADO * (1 - 2 * MARGEN)) / max(w, h)
    nuevo = im.resize((max(1, round(w * esc)), max(1, round(h * esc))), Image.LANCZOS)
    lienzo = Image.new('RGB', (LADO, LADO), color_borde(im))
    lienzo.paste(nuevo, ((LADO - nuevo.width) // 2, (LADO - nuevo.height) // 2))
    return lienzo, (w, h)


def descargar(url, intentos=3):
    ultimo = None
    for k in range(intentos):
        try:
            r = requests.get(url, headers=UA, timeout=25)
            if r.status_code == 200 and r.content:
                return r.content
            ultimo = 'HTTP %s' % r.status_code
        except Exception as e:
            ultimo = str(e)[:60]
        time.sleep(1.2 * (k + 1))
    raise RuntimeError(ultimo or 'sin respuesta')


def hoja(items, destino, n):
    cols, filas, c = 5, 3, 230
    H = Image.new('RGB', (cols * c, filas * c), (20, 24, 36))
    d = ImageDraw.Draw(H)
    for i, (nombre, im) in enumerate(items):
        x, y = (i % cols) * c, (i // cols) * c
        H.paste(im.resize((c - 16, c - 30), Image.LANCZOS), (x + 8, y + 22))
        d.text((x + 8, y + 5), nombre, fill=(0, 242, 254))
    H.save(destino / ('hoja_%02d.jpg' % n), quality=86)


def main():
    ap = argparse.ArgumentParser(description='Baja y prepara las fotos de los gadgets en tendencia.')
    ap.add_argument('--csv', default='LISTA_FOTOS_TENDENCIAS.csv')
    ap.add_argument('--carpeta', default='img')
    ap.add_argument('--limite', type=int, default=0)
    ap.add_argument('--ids', help='números de producto separados por coma (ej. 2001,2050)')
    ap.add_argument('--forzar', action='store_true', help='rehacer aunque ya exista')
    ap.add_argument('--pausa', type=float, default=0.25, help='segundos entre descargas (cortesía con el servidor)')
    a = ap.parse_args()

    if not Path(a.csv).exists():
        sys.exit('No encuentro %s. Ponlo en la misma carpeta del script.' % a.csv)
    with open(a.csv, encoding='utf-8-sig', newline='') as f:
        filas = [r for r in csv.DictReader(f, delimiter=';')]
    if a.ids:
        quiero = {'t-%s.webp' % x.strip() for x in a.ids.split(',') if x.strip()}
        filas = [r for r in filas if r['archivo'] in quiero]
    if a.limite:
        filas = filas[:a.limite]
    carpeta, rev = Path(a.carpeta), Path('revision_tendencias')
    carpeta.mkdir(exist_ok=True); rev.mkdir(exist_ok=True)

    log, muestras, hojas, cuenta = [], [], 0, {}
    t0 = time.time()
    for i, r in enumerate(filas, 1):
        destino = carpeta / r['archivo']
        estado, tam = '', ''
        if destino.exists() and not a.forzar:
            estado = 'ya_estaba'
        else:
            try:
                datos = descargar(r['url'])
                im, (w, h) = cuadrar(Image.open(io.BytesIO(datos)))
                im.save(destino, 'WEBP', quality=88, method=6)
                tam = '%dx%d' % (w, h)
                estado = 'ok' if max(w, h) >= 300 else 'ok_foto_pequena'
                muestras.append((r['archivo'], im))
            except Exception as e:
                estado = 'error: ' + str(e)[:60]
            time.sleep(a.pausa)
        k = estado.split(':')[0]
        cuenta[k] = cuenta.get(k, 0) + 1
        log.append((r['archivo'], r['producto'], estado, tam, r['url']))
        if len(muestras) == 15:
            hojas += 1; hoja(muestras, rev, hojas); muestras = []
        if i % 20 == 0 or i == len(filas):
            print('[%d/%d] ... %d s' % (i, len(filas), int(time.time() - t0)))
    if muestras:
        hojas += 1; hoja(muestras, rev, hojas)
    with open(rev / 'fotos_log.csv', 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f, delimiter=';'); w.writerow(['archivo', 'producto', 'estado', 'tamano_original', 'url']); w.writerows(log)
    print('\nResumen:', ', '.join('%s: %d' % (k, v) for k, v in sorted(cuenta.items())))
    print('Fotos en %s/  |  hojas para revisar en %s/ (%d)  |  detalle en %s/fotos_log.csv' % (carpeta, rev, hojas, rev))
    errores = [l for l in log if l[2].startswith('error')]
    if errores:
        print('\nNo se pudieron bajar (repite el comando para reintentar):')
        for l in errores[:15]:
            print('  ', l[0], '-', l[1][:40], '-', l[2])
    print('\nSiguiente paso:  git add img  &&  git commit -m "Fotos de gadgets"  &&  git push')


if __name__ == '__main__':
    main()
