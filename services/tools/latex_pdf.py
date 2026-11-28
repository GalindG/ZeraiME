"""PDF con LaTeX: portada, investigación, compilación y edición iterativa."""
import os
import re
import shutil
import subprocess
from pathlib import Path

from services import pdf_sesion
from services.run_context import actual, comprobar
from services.tools.archivos_util import destino_unico, resolver_entrada, resolver_salida

_BIN_CANDIDATOS = (
    Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/MiKTeX/miktex/bin/x64",
    Path(os.environ.get("ProgramFiles", "")) / "MiKTeX/miktex/bin/x64",
    Path(os.environ.get("ProgramFiles", "")) / "MiKTeX/miktex/bin",
)


def _bin():
    for base in _BIN_CANDIDATOS:
        exe = base / "pdflatex.exe"
        if exe.is_file():
            return base, exe
    exe = shutil.which("pdflatex")
    if exe:
        return Path(exe).parent, Path(exe)
    return None, None


def estado_latex():
    base, exe = _bin()
    return {"disponible": bool(exe), "pdflatex": str(exe or ""),
            "bin": str(base or "")}


def _tex(texto):
    texto = str(texto or "")
    reemplazos = {
        "\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$",
        "#": r"\#", "_": r"\_", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
        "Ω": r"\(\Omega\)", "ω": r"\(\omega\)", "µ": r"\(\mu\)", "μ": r"\(\mu\)",
        "Δ": r"\(\Delta\)", "±": r"\(\pm\)", "×": r"\(\times\)", "÷": r"\(\div\)",
        "→": r"\(\rightarrow\)", "←": r"\(\leftarrow\)",
        "↑": r"\(\uparrow\)", "↓": r"\(\downarrow\)",
        "≤": r"\(\leq\)", "≥": r"\(\geq\)", "≠": r"\(\ne\)", "≈": r"\(\approx\)",
        "−": r"\(-\)", "′": r"\(\prime\)", "²": r"\({}^2\)", "³": r"\({}^3\)",
    }
    reemplazos.update({c: r"\({}_" + str(n) + r"\)" for n, c in enumerate("₀₁₂₃₄₅₆₇₈₉")})
    return texto.translate(str.maketrans(reemplazos))


def _parrafos(texto):
    return [p.strip() for p in re.split(r"\n\s*\n|[ \t]+\|\|[ \t]+", str(texto or "")) if p.strip()]


def _vineta_bibliografica(item):
    texto = str(item).strip()
    enlace = re.search(r"(?:^|\s)(https?://[^\s]+)$", texto)
    if not enlace:
        return _tex(texto)
    url = enlace[1].replace("{", "%7B").replace("}", "%7D").replace("\\", "%5C")
    titulo = texto[:enlace.start()].rstrip()
    if titulo:
        return r"\href{" + url + "}{" + _tex(titulo) + "}"
    return r"\url{" + url + "}"


def _bloque_tabla(filas):
    if not filas:
        return []
    columnas = max(1, len(filas[0]))
    ancho = 0.88 / columnas
    especificacion = "".join(
        r"p{" + f"{ancho:.3f}" + r"\textwidth}" for _ in range(columnas))
    lineas = [
        r"\begin{center}\begin{tabular}{" + especificacion + "}",
        r"\toprule",
        " & ".join(_tex(c) for c in filas[0]) + r" \\",
        r"\midrule",
    ]
    for fila in filas[1:]:
        lineas.append(" & ".join(_tex(c) for c in fila) + r" \\")
    lineas += [r"\bottomrule", r"\end{tabular}\end{center}"]
    return lineas


def _normalizar_contenido(secciones):
    if not secciones:
        return []
    if isinstance(secciones, str):
        texto = secciones.strip()
        if texto.startswith(("[", "{")):
            try:
                import json
                datos = json.loads(texto)
                return _normalizar_contenido(datos)
            except ValueError:
                pass
        return [{"titulo": "Contenido", "texto": texto}]
    if isinstance(secciones, dict):
        if "secciones" in secciones:
            return _normalizar_contenido(secciones.get("secciones"))
        return [secciones]
    if isinstance(secciones, (list, tuple)):
        normalizadas = []
        for item in secciones:
            if isinstance(item, dict):
                normalizadas.append(item)
            elif isinstance(item, str):
                normalizadas.append({"titulo": "Contenido", "texto": item})
        return normalizadas
    return [{"titulo": "Contenido", "texto": str(secciones)}]


def _urls(texto):
    vistos = []
    for url in re.findall(r"https?://[^\s\)\]\}]+", str(texto or "")):
        if url not in vistos:
            vistos.append(url)
    return vistos[:30]


_EXTENSIONES_IMAGEN = {".png", ".jpg", ".jpeg", ".pdf"}


def _preparar_imagen(ruta, destino_dir):
    try:
        origen = resolver_entrada(ruta)
        if not origen.is_file():
            return None, False
        destino_dir.mkdir(parents=True, exist_ok=True)
        base = re.sub(r"[^A-Za-z0-9]+", "-", origen.stem).strip("-").lower()
        base = base[:48] or "imagen"
        if origen.suffix.lower() in _EXTENSIONES_IMAGEN:
            destino = destino_dir / f"{base}{origen.suffix.lower()}"
            if destino.exists():
                if destino.resolve() == origen.resolve():
                    return destino, False
                destino = destino_unico(destino)
            copiada = origen.resolve() != destino.resolve()
            if copiada:
                shutil.copy2(origen, destino)
            return destino, copiada
        from PIL import Image
        destino = destino_unico(destino_dir / f"{base}.png")
        with Image.open(origen) as imagen:
            imagen.convert("RGB").save(destino, "PNG")
        return destino, True
    except Exception:
        return None, False


def _plantilla(titulo, autor, margenes, interlineado, portada, contenido,
               fuentes, imagen_portada=None, *, encabezado=True):
    lineas = [
        r"\documentclass[12pt]{article}",
        r"\usepackage[utf8]{inputenc}",
        r"\usepackage[T1]{fontenc}",
        r"\usepackage[spanish]{babel}",
        r"\usepackage{lmodern}",
        r"\usepackage{geometry}",
        r"\geometry{margin=" + _tex(margenes) + "}",
        r"\usepackage{graphicx}",
        r"\usepackage[colorlinks=true,linkcolor=black,urlcolor=blue]{hyperref}",
        r"\usepackage{enumitem}",
        r"\usepackage{booktabs}",
        r"\usepackage{array}",
        r"\usepackage{xcolor}",
        r"\usepackage{titlesec}",
        r"\usepackage{fancyhdr}",
        r"\linespread{" + _tex(interlineado) + r"}",
        r"\newcommand{\MiTitulo}{" + _tex(titulo) + "}",
        r"\newcommand{\MiAutor}{" + _tex(autor) + "}",
        r"\newcommand{\MiFecha}{" + r"\today" + "}",
        r"\newcommand{\MiMargen}{" + _tex(margenes) + "}",
        r"\newcommand{\MiInterlineado}{" + _tex(interlineado) + "}",
        r"\title{\MiTitulo}\author{\MiAutor}\date{\MiFecha}",
        (r"\pagestyle{fancy}\fancyhf{}\cfoot{\thepage}"
         if portada or encabezado else r"\pagestyle{empty}"),
        r"\begin{document}",
    ]
    if portada:
        lineas += [
            r"\begin{titlepage}", r"\centering", r"\vspace*{3cm}",
            r"{\Huge\bfseries \MiTitulo\par}", r"\vspace{1.5cm}",
        ]
        if imagen_portada:
            lineas += [r"\includegraphics[width=0.55\textwidth]{" +
                       _tex(Path(imagen_portada).name) + r"}\par", r"\vspace{1cm}"]
        lineas += [
            r"{\Large \MiAutor\par}", r"\vfill",
            r"{\large \MiFecha\par}", r"\end{titlepage}",
            r"\tableofcontents", r"\newpage",
        ]
    elif encabezado:
        lineas += [r"\maketitle", r"\tableofcontents", r"\newpage"]
    for sec in contenido or []:
        if isinstance(sec, dict):
            if sec.get("nueva_pagina"):
                lineas.append(r"\newpage")
            titulo_sec = sec.get("titulo") or "Sección"
            lineas.append(r"\section{" + _tex(titulo_sec) + "}")
            for parrafo in _parrafos(sec.get("texto")):
                lineas.append(_tex(parrafo) + r"\par")
            for imagen in sec.get("imagenes") or []:
                ruta_img = imagen.get("ruta") if isinstance(imagen, dict) else imagen
                if not ruta_img:
                    continue
                lineas.append(
                    r"\begin{center}\includegraphics[width=0.78\textwidth,"
                    r"height=0.35\textheight,keepaspectratio]{" +
                    _tex(Path(ruta_img).name) + r"}\end{center}")
                leyenda = imagen.get("leyenda") if isinstance(imagen, dict) else ""
                if leyenda:
                    lineas.append(r"\begin{center}\small " + _tex(leyenda)
                                  + r"\end{center}")
                explicacion = (imagen.get("explicacion")
                               if isinstance(imagen, dict) else "")
                if explicacion:
                    lineas.append(r"\begin{center}\small "
                                  + _tex(explicacion) + r"\end{center}")
            bibliografia = str(titulo_sec).strip().casefold() in {"bibliografía", "referencias"}
            for item in sec.get("bullets") or []:
                contenido_item = _vineta_bibliografica(item) if bibliografia else _tex(item)
                lineas.append(r"\begin{itemize}\item " + contenido_item + r"\end{itemize}")
            if sec.get("tabla"):
                lineas += _bloque_tabla(sec["tabla"])
            for sub in sec.get("subsecciones") or []:
                if not isinstance(sub, dict):
                    continue
                lineas.append(r"\subsection{" + _tex(sub.get("titulo") or "Apartado") + "}")
                for parrafo in _parrafos(sub.get("texto")):
                    lineas.append(_tex(parrafo) + r"\par")
                for imagen in sub.get("imagenes") or []:
                    ruta_img = imagen.get("ruta") if isinstance(imagen, dict) else imagen
                    if not ruta_img:
                        continue
                    lineas.append(
                        r"\begin{center}\includegraphics[width=0.72\textwidth,"
                        r"height=0.32\textheight,keepaspectratio]{" +
                        _tex(Path(ruta_img).name) + r"}\end{center}")
                    leyenda = (imagen.get("leyenda")
                               if isinstance(imagen, dict) else "")
                    if leyenda:
                        lineas.append(r"\begin{center}\small " + _tex(leyenda)
                                      + r"\end{center}")
                for item in sub.get("bullets") or []:
                    lineas.append(r"\begin{itemize}\item " + _tex(item)
                                  + r"\end{itemize}")
                if sub.get("tabla"):
                    lineas += _bloque_tabla(sub["tabla"])
        else:
            lineas.append(r"\section{Contenido}")
            for parrafo in _parrafos(sec):
                lineas.append(_tex(parrafo) + r"\par")
    if fuentes:
        lineas.append(r"\section*{Fuentes}")
        lineas.append(r"\begin{itemize}")
        for fuente in fuentes:
            if fuente.startswith("http"):
                lineas.append(r"\item \url{" + fuente.replace("}", "%7D") + "}")
            else:
                lineas.append(r"\item " + _tex(fuente))
        lineas.append(r"\end{itemize}")
    lineas.append(r"\end{document}")
    return "\n".join(lineas)


def _compilar(tex_path, timeout=240, *, debe_detenerse=None):
    from services.run_context import comunicar
    from services.tools.ejecutar import _matar_arbol

    base, exe = _bin()
    if not exe:
        return {"ok": False, "error": "LaTeX no está instalado. Instala MiKTeX."}
    env = dict(os.environ)
    env["PATH"] = str(base) + os.pathsep + env.get("PATH", "")
    for _ in range(2):
        try:
            with subprocess.Popen(
                [str(exe), "-interaction=nonstopmode", "-halt-on-error",
                 "-enable-installer", tex_path.name],
                cwd=str(tex_path.parent), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, errors="replace", env=env, start_new_session=os.name != "nt",
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as proc:
                try:
                    stdout, _ = comunicar(proc, timeout, _matar_arbol,
                                          debe_detenerse=debe_detenerse)
                except subprocess.TimeoutExpired:
                    _matar_arbol(proc)
                    raise
        except subprocess.TimeoutExpired:
            return {"ok": False, "error": "LaTeX excedió el tiempo de compilación."}
        if proc.returncode != 0:
            log = tex_path.with_suffix(".log")
            detalle = ""
            if log.exists():
                detalle = log.read_text(encoding="utf-8", errors="ignore")[-4000:]
            detalle += "\n" + (stdout or "")[-1500:]
            return {"ok": False, "error": detalle.strip(),
                    "tex": str(tex_path)}
    pdf = tex_path.with_suffix(".pdf")
    if not pdf.exists():
        return {"ok": False, "error": "LaTeX no generó el PDF.", "tex": str(tex_path)}
    return {"ok": True, "pdf": str(pdf), "tex": str(tex_path),
            "log": str(tex_path.with_suffix(".log"))}


@pdf_sesion.registrar("Creación")
def crear_pdf_latex(ruta, titulo="Documento", autor="", secciones=None,
                    margenes="2.5cm", interlineado="1.15", portada=True,
                    investigar=False, consulta="", imagen_portada=None, *, debe_detenerse=None,
                    encabezado=True):
    destino = resolver_salida(ruta)
    if destino.suffix.lower() != ".pdf":
        destino = destino.with_suffix(".pdf")
    if actual() and not pdf_sesion.carpeta_del_trabajo():
        with pdf_sesion.trabajo() as carpeta:
            resultado = crear_pdf_latex(
                carpeta / destino.name, titulo, autor, secciones, margenes, interlineado,
                portada, investigar, consulta, imagen_portada, debe_detenerse=debe_detenerse,
                encabezado=encabezado)
            if resultado.get("ok"):
                pdf_sesion.publicar_pdf(resultado["pdf"], destino, reemplazar=True)
                md = pdf_sesion.guardar_markdown(
                    destino, titulo, autor, _normalizar_contenido(secciones),
                    [f"Compilado desde {resultado['tex']}."])
                _registrar_fuente(destino, resultado["tex"])
                resultado.update(pdf=str(destino), salidas=[str(destino), str(md)])
            return resultado
    contenido = _normalizar_contenido(secciones)
    fuentes = []
    investigacion = ""
    if investigar:
        from services.investigacion import investigar as _investigar
        investigacion = _investigar(consulta or titulo, profundidad="completa")
        fuentes = _urls(investigacion)
        contenido = list(contenido) + [{"titulo": "Investigación",
                                        "texto": investigacion[:14000]}]
    tex_path = destino.with_suffix(".tex")
    contenido = [dict(sec) if isinstance(sec, dict) else sec
                 for sec in contenido]
    from services.tools.graficas import expandir_graficas
    temporales = expandir_graficas(contenido, destino.parent)
    for sec in contenido:
        if not isinstance(sec, dict):
            continue
        preparadas = []
        items_imagen = list(sec.get("imagenes") or [])
        if sec.get("imagen"):
            items_imagen.insert(0, sec["imagen"])
        for item in items_imagen:
            ruta_img = item.get("ruta") if isinstance(item, dict) else item
            ruta_local, copiada = _preparar_imagen(ruta_img, destino.parent)
            if ruta_local:
                preparadas.append({
                    "ruta": ruta_local.name,
                    "leyenda": (item.get("leyenda") if isinstance(item, dict)
                                else ""),
                })
                if copiada:
                    temporales.append(ruta_local)
        if preparadas:
            sec["imagenes"] = preparadas
        else:
            sec.pop("imagenes", None)
    imagen = None
    if imagen_portada:
        imagen, copiada = _preparar_imagen(imagen_portada, destino.parent)
        if imagen and copiada:
            temporales.append(imagen)
    texto_tex = _plantilla(titulo, autor, margenes, interlineado, portada,
                           contenido, fuentes, imagen, encabezado=encabezado)
    tex_path.write_text(texto_tex, encoding="utf-8")
    try:
        resultado = _compilar(tex_path, debe_detenerse=debe_detenerse)
    finally:
        for temporal in (temporales if not pdf_sesion.carpeta_del_trabajo() else ()):
            try:
                temporal.unlink(missing_ok=True)
            except OSError:
                pass
    resultado["pdf"] = str(destino)
    return resultado


def _editar_campo(texto, campo, valor):
    patron = re.compile(r"(\\newcommand\{\\" + campo + r"\}\{)(.*?)(\})", re.DOTALL)
    return patron.sub(lambda m: m.group(1) + _tex(valor) + m.group(3), texto)


def _registrar_fuente(destino, fuente):
    from services.sessions import manager
    sid = actual().session_id
    fuentes = (manager.obtener(sid) or {}).get("fuentes_latex") or {}
    fuentes[str(Path(destino).resolve())] = str(fuente)
    manager.actualizar(sid, fuentes_latex=fuentes)


@pdf_sesion.registrar("Edición")
def editar_pdf_latex(ruta, titulo=None, autor=None, margenes=None,
                     interlineado=None, reemplazos=None, *, destino=None):
    origen = resolver_entrada(ruta)
    if destino:
        if origen.suffix.casefold() != ".tex" or not origen.is_file():
            raise ValueError("Para compilar a un destino explícito, indica una fuente .tex existente.")
        salida = resolver_salida(destino)
        if salida.suffix.casefold() != ".pdf":
            raise ValueError("El destino debe tener extensión .pdf.")
        with pdf_sesion.trabajo() as carpeta:
            copia = carpeta / origen.name
            shutil.copyfile(origen, copia)
            with pdf_sesion.interno():
                resultado = editar_pdf_latex(copia, titulo, autor, margenes, interlineado, reemplazos)
            if resultado.get("ok"):
                comprobar()
                pdf_sesion.publicar_pdf(resultado["pdf"], salida, reemplazar=True)
                if actual():
                    _registrar_fuente(salida, resultado["tex"])
                resultado.update(pdf=str(salida), salidas=[str(salida)])
            return resultado
    tex = origen.with_suffix(".tex") if origen.suffix.lower() == ".pdf" else origen
    if actual() and origen.suffix.lower() == ".pdf" and not tex.is_file():
        from services.sessions import manager
        fuentes = (manager.obtener(actual().session_id) or {}).get("fuentes_latex") or {}
        guardado = fuentes.get(str(origen))
        if guardado:
            fuente = Path(guardado)
            if not fuente.is_file():
                raise FileNotFoundError(f"Falta la fuente {fuente.name}. Adjunta el LaTeX y sus imágenes.")
            with pdf_sesion.trabajo(fuente.parent.name) as carpeta:
                if fuente.parent != carpeta:
                    raise ValueError("La fuente LaTeX no pertenece a este trabajo.")
                resultado = editar_pdf_latex(fuente, titulo, autor, margenes, interlineado, reemplazos)
                if resultado.get("ok"):
                    pdf_sesion.publicar_pdf(resultado["pdf"], origen, reemplazar=True)
                    md = origen.with_suffix(".md")
                    if md.is_file():
                        from utils.atomic_store import escribir_texto
                        contenido = md.read_text(encoding="utf-8")
                        for anterior, nuevo in (reemplazos or {}).items():
                            contenido = contenido.replace(anterior, nuevo)
                        if titulo:
                            contenido = re.sub(r"^# .*", lambda _: f"# {titulo}", contenido, count=1)
                        escribir_texto(md, contenido)
                    resultado.update(pdf=str(origen), salidas=[str(origen)] + ([str(md)] if md.is_file() else []))
                return resultado
    if not tex.exists():
        raise FileNotFoundError(f"No encontré el .tex de {origen}")
    texto = tex.read_text(encoding="utf-8")
    if titulo:
        texto = _editar_campo(texto, "MiTitulo", titulo)
    if autor:
        texto = _editar_campo(texto, "MiAutor", autor)
    if margenes:
        texto = _editar_campo(texto, "MiMargen", margenes)
        texto = re.sub(r"\\geometry\{margin=[^}]*\}", r"\\geometry{margin=" + _tex(margenes) + "}", texto)
    if interlineado:
        texto = _editar_campo(texto, "MiInterlineado", interlineado)
        texto = re.sub(r"\\linespread\{[^}]*\}", r"\\linespread{" + _tex(interlineado) + "}", texto)
    for viejo, nuevo in (reemplazos or {}).items():
        texto = texto.replace(viejo, nuevo)
    tex.write_text(texto, encoding="utf-8")
    return _compilar(tex)


def _h_latex_estado(p):
    estado = estado_latex()
    return ("LaTeX disponible: " + estado["pdflatex"] if estado["disponible"]
            else "LaTeX no disponible. Instala MiKTeX o usa PDF simple.")


def _h_pdf_latex_crear(p):
    from services.tools.avanzado import exigir
    exigir()
    try:
        r = crear_pdf_latex(
            p.get("ruta") or p.get("archivo") or "documento.pdf",
            p.get("titulo") or "Documento", p.get("autor") or "",
            p.get("secciones") or p.get("contenido") or [],
            p.get("margenes") or "2.5cm", str(p.get("interlineado") or "1.15"),
            bool(p.get("portada", True)), bool(p.get("investigar")),
            p.get("consulta") or "", p.get("imagen_portada"))
        if r.get("ok"):
            return f"OK PDF LaTeX: {r.get('pdf')} (fuente {r.get('tex')})"
        return "ERROR LaTeX:\n" + (r.get("error") or "")[-3000:]
    except Exception as exc:
        return f"ERROR PDF LaTeX: {exc}"


def _h_pdf_latex_editar(p):
    from services.tools.avanzado import exigir
    from services.tools.archivos import TextoArchivo
    exigir()
    try:
        reemplazos = p.get("reemplazos") or {}
        if isinstance(reemplazos, str):
            import json
            reemplazos = json.loads(reemplazos)
        if not isinstance(reemplazos, dict):
            raise ValueError("reemplazos debe ser un objeto JSON.")
        r = editar_pdf_latex(
            p.get("ruta") or p.get("archivo") or p.get("nombre"),
            p.get("titulo"), p.get("autor"), p.get("margenes"),
            p.get("interlineado"), reemplazos, destino=p.get("destino"))
        if r.get("ok"):
            return TextoArchivo(f"OK PDF actualizado: {r.get('pdf')}", {"ok": True, "ruta": r["pdf"]})
        return "ERROR LaTeX:\n" + (r.get("error") or "")[-3000:]
    except Exception as exc:
        return f"ERROR al editar PDF LaTeX: {exc}"
