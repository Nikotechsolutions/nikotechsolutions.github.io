#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
generar_precios.py - Convierte tu Excel privado de precios en el archivo que lee la tienda: precios-tendencias.js
(solo "número de producto -> precio de venta"; NO lleva costos ni ganancias).

CUANDO USARLO: cada vez que cambies la regla (hoja "Reglas") o un costo (hoja "Productos") en tu Excel y quieras que la tienda muestre los precios nuevos.

PASOS (en la terminal de Codespaces, en la carpeta del sitio):
    1. Sube tu PRECIOS_HOMETECH_PRIVADO.xlsx a la carpeta (arrástralo al explorador de archivos).
    2. pip install openpyxl
    3. python generar_precios.py
    4. git pull  &&  git add precios-tendencias.js .gitignore  &&  git commit -m "Precios actualizados"  &&  git push
    5. Borra el Excel de Codespaces (clic derecho -> Delete). El script ya agregó *.xlsx a .gitignore para que nunca se suba por error.

Qué hace:
  - Lee el "Precio de venta" de cada producto marcado PUBLICAR (tal como lo calcula tu Excel).
  - Verifica los precios con la regla de la hoja "Reglas" y te avisa si algo no coincide.
  - Te dice cuántos precios cambiaron frente al archivo anterior.
"""
import glob, math, re, sys
from pathlib import Path

try:
    import openpyxl
except ImportError:
    sys.exit('Falta instalar openpyxl. Ejecuta:  pip install openpyxl')

SALIDA = Path('precios-tendencias.js')


def calcular(costo, r):
    """Misma regla de la hoja Reglas: r = (tope1, fija, tope2, pct_medio, pct_alto, min_alto, red_bajo, red_alto)."""
    tope1, fija, tope2, pm, pa, mina, rb, ra = r
    if costo <= tope1:
        g = fija
    elif costo <= tope2:
        g = max(fija, costo * pm)
    else:
        g = max(mina, costo * pa)
    x = round(costo + g, 2)
    paso = rb if x < 100000 else ra
    return math.ceil(x / paso) * paso


def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else None
    ruta = arg or next(iter(sorted(glob.glob('PRECIOS_HOMETECH*.xlsx'))), None)
    if not ruta or not Path(ruta).exists():
        sys.exit('No encuentro el Excel. Súbelo a esta carpeta (PRECIOS_HOMETECH_PRIVADO.xlsx) o escribe:  python generar_precios.py archivo.xlsx')
    wb = openpyxl.load_workbook(ruta, data_only=True)
    if 'Productos' not in wb.sheetnames or 'Reglas' not in wb.sheetnames:
        sys.exit('Este Excel no tiene las hojas "Reglas" y "Productos". ¿Es el archivo correcto?')
    reglas = [wb['Reglas'].cell(r, 2).value for r in range(4, 12)]
    if any(v is None for v in reglas):
        sys.exit('La hoja "Reglas" tiene celdas vacías entre B4 y B11. Revisa que todas tengan valor.')
    ws = wb['Productos']
    cab = {str(c.value).strip(): i for i, c in enumerate(ws[1]) if c.value}
    for need in ('Qué hacer', 'Costo mayorista', 'Precio de venta'):
        if need not in cab:
            sys.exit('Falta la columna "%s" en la hoja Productos.' % need)
    col_id = cab.get('ID en la tienda')
    filas, siguiente, sin_valor, difieren = {}, 2000, 0, []
    for r in ws.iter_rows(min_row=2, values_only=True):
        est = r[cab['Qué hacer']]
        if not est or not str(est).startswith('PUBLICAR'):
            continue
        siguiente += 1
        pid = r[col_id] if col_id is not None and r[col_id] else siguiente
        costo, precio = r[cab['Costo mayorista']], r[cab['Precio de venta']]
        if not isinstance(costo, (int, float)):
            sys.exit('Hay un costo que no es número (producto %s).' % pid)
        esperado = calcular(costo, reglas)
        if not isinstance(precio, (int, float)):
            sin_valor += 1
            precio = esperado
        elif abs(precio - esperado) > 0.5:
            difieren.append((pid, precio, esperado))
        if precio <= 0:
            sys.exit('El producto %s quedó con precio 0 o negativo. Revisa su costo.' % pid)
        filas[int(pid)] = int(round(precio))
    if len(filas) < 100:
        sys.exit('Solo encontré %d productos para publicar: parece que el Excel no es el correcto o está incompleto.' % len(filas))
    anterior = {}
    if SALIDA.exists():
        anterior = {int(a): int(b) for a, b in re.findall(r'(\d{4}):\s*(\d+)', SALIDA.read_text(encoding='utf-8'))}
    cambiaron = [k for k in filas if anterior.get(k) != filas[k]]
    lineas = ['  %d: %d,' % (k, filas[k]) for k in sorted(filas)]
    SALIDA.write_text(
        '/* Precios de venta de los "Gadgets en tendencia" (número de producto: precio en COP).\n'
        '   Lo genera generar_precios.py a partir de tu Excel privado. NO contiene costos.\n'
        '   Los cambios hechos desde el panel (ajustes.js) siempre tienen prioridad sobre estos precios. */\n'
        'const AJ_PRECIOS_TR = {\n' + '\n'.join(lineas) + '\n};\n', encoding='utf-8')
    gi = Path('.gitignore')
    txt = gi.read_text(encoding='utf-8') if gi.exists() else ''
    if '*.xlsx' not in txt:
        gi.write_text(txt + ('\n' if txt and not txt.endswith('\n') else '') + '*.xlsx\n', encoding='utf-8')
        print('Protección: agregué *.xlsx a .gitignore para que tu Excel privado nunca se suba a GitHub.')
    pv = list(filas.values())
    print('Listo: %d precios en %s (desde %s hasta %s).' % (len(filas), SALIDA, '$%s' % format(min(pv), ','), '$%s' % format(max(pv), ',')))
    print('Precios que cambiaron frente al archivo anterior: %d' % (len(cambiaron) if anterior else len(filas)))
    if sin_valor:
        print('Aviso: %d precios no estaban calculados en el Excel (ábrelo y guárdalo en Excel); los calculé con la regla de "Reglas".' % sin_valor)
    if difieren:
        print('ATENCIÓN: %d precios del Excel no coinciden con la regla de la hoja "Reglas" (por ejemplo, un precio escrito a mano). Se usó el del Excel:' % len(difieren))
        for pid, a, b in difieren[:8]:
            print('   producto %s: Excel %s, regla %s' % (pid, a, b))
    print('\nSiguiente paso:  git pull && git add precios-tendencias.js .gitignore && git commit -m "Precios actualizados" && git push')
    print('Después borra el Excel de Codespaces (clic derecho -> Delete).')


if __name__ == '__main__':
    main()
