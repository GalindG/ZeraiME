"""Acciones explícitas que no necesitan que un modelo pequeño genere llamadas."""
from pathlib import Path
import os
import random
import re
import shutil
import subprocess
import sys
import webbrowser

from services.chat_rapido import normalizar
from services.run_context import actual, comprobar


def _libro(mensaje, base, permitir):
    filas = re.search(r"\b(\d+)\s+(?:filas|registros|renglones)\b", mensaje, re.I)
    columnas = re.search(r"\bcolumnas?\s*[:\-]?\s*([^.;\n]+)", mensaje, re.I)
    if not filas or not columnas:
        return None
    cantidad = int(filas[1])
    titulos = [v.strip(" \"'") for v in re.split(r",|\s+y\s+", columnas[1]) if v.strip()]
    if not (1 <= cantidad <= 5000 and 1 <= len(titulos) <= 40):
        return "Usa entre 1 y 5000 filas y hasta 40 columnas."
    nombre = re.search(r"\b([\w-]+\.xlsx)\b", mensaje, re.I)
    path = base / (nombre[1] if nombre else "Datos.xlsx")
    if path.exists():
        return f"Ya existe {path.name}. Elige otro nombre para conservarlo."
    if not permitir("crear_excel", {"ruta": str(path), "filas": cantidad}):
        return "Creación del libro cancelada."
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.table import Table, TableStyleInfo
    wb = Workbook()
    ws = wb.active
    ws.title = "Datos"
    ws.freeze_panes = "A2"
    for j, titulo in enumerate(titulos, 1):
        c = ws.cell(1, j, titulo)
        c.data_type = "s"
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="254761")
        ws.column_dimensions[get_column_letter(j)].width = min(50, max(19, len(titulo)+5))
    rng = random.Random()
    for i in range(1, cantidad + 1):
        row = []
        for titulo in titulos:
            clave = normalizar(titulo)
            if clave in ("id", "numero", "folio"):
                valor = i
            elif clave in ("producto", "articulo"):
                valor = rng.choice(["Lápiz", "Teclado", "Cuaderno", "Monitor", "Carpeta", "Ratón"])
            elif clave in ("nombre", "cliente"):
                valor = rng.choice(["Alma", "Leo", "Sofía", "Daniel", "Ana", "Liz"])
            elif clave in ("precio", "importe", "costo", "precio unitario"):
                valor = round(rng.uniform(5, 900), 2)
            elif clave in ("categoria", "area"):
                valor = rng.choice(["Oficina", "Hogar", "Tecnología"])
            else:
                valor = rng.randint(1, 100)
            row.append(valor)
        ws.append(row)
    if len(set(t.casefold() for t in titulos)) == len(titulos):
        table = Table(displayName="DatosEjemplo", ref=ws.dimensions)
        table.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
        ws.add_table(table)
    comprobar()
    from io import BytesIO
    buf = BytesIO()
    wb.save(buf)
    with path.open("xb") as f:
        f.write(buf.getvalue())
    return f"Guardé {path.name} con {cantidad} filas de datos simulados y {len(titulos)} columnas."


def _abrir(programa, config, permitir):
    from services.tools.programas import buscar_programas, elegir_programa, _h_registrar_programa
    catalogo = config.get("programas") or {}
    alias = programa.casefold().strip()
    if alias in ("bloc de notas", "notepad"):
        alias = "notepad"
    ruta = catalogo.get(alias)
    if not ruta and os.name == "nt" and alias == "notepad":
        ruta = str(Path(os.environ["SystemRoot"]) / "System32/notepad.exe")
    if not ruta:
        candidato = elegir_programa(buscar_programas(alias, config=config), alias)
        ruta = candidato and candidato.get("ruta")
    if not ruta or not Path(ruta).is_file():
        return None
    if not permitir("abrir programa", {"programa": alias, "ruta": ruta}):
        return "Apertura cancelada."
    comprobar()
    if os.name == "nt":
        os.startfile(ruta)
    elif os.access(ruta, os.X_OK):
        subprocess.Popen([ruta], start_new_session=True)
    else:
        return "No se encontró un ejecutable."
    if alias not in catalogo and os.name == "nt":
        _h_registrar_programa({"nombre": alias, "alias": alias, "ruta": ruta})
    return f"Abrí {programa}."


def intentar(texto, config, permiso, comentario):
    s = normalizar(texto)
    if not actual():
        return None
    base = Path(actual().workspace)
    def permitir(nombre, datos):
        return bool(permiso and permiso(nombre, datos))
    if re.search(r"\b(excel|xlsx)\b", s) and re.search(r"\b(aleatorios|aleatorias|ficticios|simulados|al azar)\b", s):
        return _libro(texto, base, permitir)
    if (re.match(r"^(?:por favor )?(?:organiza|ordena|clasifica) ", s)
            and "carpeta" in s and re.search(r"\bpor (?:tipo|extension)", s)):
        from services.tools.control_equipo import _h_organizar_archivos
        from services.confirmaciones import confirmaciones
        carpeta = re.search(r'["«]([^"»]+)["»]', texto)
        if not carpeta and not re.search(r"\b(?:esta carpeta|carpeta actual)\b", s):
            return 'Indica el nombre de la carpeta entre comillas.'
        objetivo = (base / carpeta[1]).resolve() if carpeta else base
        if not objetivo.is_relative_to(base.resolve()):
            return "Selecciona esa carpeta como proyecto antes de organizarla."
        with confirmaciones(permiso):
            return _h_organizar_archivos({"carpeta": str(objetivo)})
    abrir = re.fullmatch(r"(?:por favor[ ,]+)?(?:abre|inicia|lanza)\s+(?:el\s+)?(.{1,150})", texto.strip(), re.I)
    if not abrir:
        return None
    objetivo = abrir[1].strip().rstrip(".")
    url = re.fullmatch(r"(?:(?:navegador|pagina)\s+(?:en\s+)?)?(https?://[^\s]+)", objetivo, re.I)
    if url:
        if not permitir("abrir URL", {"url": url[1]}):
            return "Apertura cancelada."
        comprobar()
        if not webbrowser.open(url[1]):
            return "No se pudo abrir el navegador."
        hecho = "Abrí el enlace en el navegador."
    elif re.fullmatch(r"[\w .-]{2,45}", objetivo) and not re.search(r"[/\\]|\.\.", objetivo):
        hecho = _abrir(objetivo, config, permitir)
    else:
        return None
    if hecho and hecho.startswith("Abrí"):
        return comentario(hecho)
    return hecho
