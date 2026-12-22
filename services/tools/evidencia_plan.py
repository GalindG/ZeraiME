"""Evidencia del turno para cerrar pasos de creación, prueba y apertura."""

import re
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

from utils.project_paths import resolver
from utils.workspace import resolver_seguro, ruta_base

_CREACION = {"crear", "editar", "agregar", "aplicar_patch", "documento_crear",
             "documento_editar", "pdf_latex_crear", "pdf_latex_editar", "convertir_archivo"}
_PRUEBAS = {"probar", "ui_web", "ui_escritorio"}
_COMANDO_PRUEBA = re.compile(r"\b(?:pytest|unittest|test|check|ctest|playwright)\b", re.I)


def requiere_revision_pdf(item):
    texto = item["texto"].casefold()
    return (bool(re.search(r"\b(?:pdf|portada|documento)\b", texto))
            and bool(re.search(r"\b(?:visual\w*|maquetaci[oó]n|solap\w*|legibilidad)\b", texto))
            and (item.get("tipo") == "verificacion" or bool(re.search(
                r"\b(?:verific\w*|revis\w*|inspeccion\w*|comprob\w*|mira\w*|chec\w*)\b", texto))))


def revision_solo_portada(texto):
    return bool(re.search(r"\bportada\b", texto, re.I) and not re.search(
        r"\b(?:complet[oa]s?|tod[oa]s?|contenido|interior|[íi]ndice|"
        r"secci[oó]n(?:es)?|resto|dem[aá]s)\b", texto, re.I))


def huella(archivo):
    try:
        hash_archivo = sha256()
        with archivo.open("rb") as flujo:
            for bloque in iter(lambda: flujo.read(65536), b""):
                hash_archivo.update(bloque)
        return hash_archivo.hexdigest()
    except OSError:
        return None


def revision_pdf_vigente(item):
    datos = item.get("evidencia") or {}
    firmas = datos.get("firmas") or {}
    return bool(firmas and all(firma and huella(Path(ruta)) == firma for ruta, firma in firmas.items())
                and datos.get("capturas") and all(Path(ruta).is_file() for ruta in datos["capturas"]))


class _ReferenciasHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rutas = []

    def handle_starttag(self, tag, attrs):
        self.rutas.extend(valor for campo, valor in attrs if campo in ("src", "href") and valor)


def validar_html(archivo):
    parser = _ReferenciasHTML()
    try:
        parser.feed(archivo.read_text(encoding="utf-8", errors="replace"))
        parser.close()
        for referencia in parser.rutas:
            url = urlsplit(referencia.strip())
            if url.scheme or url.netloc or not url.path:
                continue
            destino = (archivo.parent / unquote(url.path.lstrip("/"))).resolve()
            if not resolver(destino, ruta_base(), todas=True):
                return f"La referencia {referencia} sale de las raíces permitidas."
            if destino.is_dir():
                destino /= "index.html"
            if not destino.is_file() or not destino.stat().st_size:
                return f"La referencia local {referencia} falta o está vacía."
    except (OSError, RuntimeError, ValueError) as exc:
        return f"No se pudieron comprobar las referencias HTML: {exc}."
    return ""


class EvidenciasPlan:
    def __init__(self):
        self.escrituras = {}
        self.aperturas = []
        self.pruebas = []
        self.capturas_documentales = {}
        self.revision = 0

    def registrar(self, herramienta, params, datos, texto, ruta_resultado, paso):
        if herramienta == "capturar_pagina" and datos.get("verificacion") == "visual_archivo":
            ruta = Path(datos["ruta"])
            clave = (ruta, datos["sha256"])
            evidencia = self.capturas_documentales.setdefault(clave, {})
            aprobadas = datos["paginas_aprobadas"]
            for captura in datos["capturas"]:
                pagina = captura["pagina"]
                if pagina in aprobadas:
                    evidencia[pagina] = captura["png"]
                elif captura["analisis"]:
                    evidencia.pop(pagina, None)
            return
        if herramienta in _CREACION:
            destino = (datos.get("ruta") or ruta_resultado or
                       params.get("destino") or params.get("ruta") or params.get("nombre"))
            ruta, _ = resolver_seguro(destino, permitir_raices=True)
            if ruta:
                archivo = Path(ruta)
                firma = huella(archivo)
                if firma:
                    self.escrituras[archivo] = firma
                    self.revision += 1
            return
        if herramienta == "abrir":
            destino = datos.get("ruta") or datos.get("url")
            if destino:
                self.aperturas.append({"destino": destino, "paso": paso, "resultado": texto[:400]})
            return
        modo = datos.get("verificacion")
        comando = str(params.get("comando") or "")
        prueba_ejecutable = (herramienta == "ejecutar" and datos.get("exit") == 0
                             and (modo == "playwright" and datos.get("script")
                                  or _COMANDO_PRUEBA.search(comando))
                             and (str(datos.get("stdout") or "").strip()
                                  or str(datos.get("stderr") or "").strip()))
        if prueba_ejecutable or herramienta in _PRUEBAS and (
                datos.get("ok") or str(texto).strip().startswith("OK")):
            firmas = {archivo: huella(archivo) for archivo in self.escrituras}
            self.pruebas.append((self.revision, firmas, {
                "paso": paso, "herramienta": herramienta, "modo": modo,
                "resultado": texto[:1200],
            }))

    def buscar(self, tipo, item, referencias):
        if not item:
            return None, "Ese paso no existe."
        if tipo == "creacion":
            actuales = [ruta for ruta, firma in self.escrituras.items()
                        if huella(ruta) == firma and ruta.is_file() and ruta.stat().st_size]
            for nombre in referencias:
                solicitado, _ = resolver_seguro(nombre, permitir_raices=True)
                candidatas = [ruta for ruta in actuales if solicitado == str(ruta) or (
                    len(Path(nombre).parts) == 1 and ruta.name.casefold() == nombre.casefold())]
                if len(candidatas) != 1:
                    return None, f"Falta crear o editar {nombre} y comprobar su contenido."
            if not actuales:
                return None, "No hay escrituras verificadas para este paso."
            for ruta in actuales:
                if ruta.name.casefold() in ("index.html", "index.htm"):
                    problema = validar_html(ruta)
                    if problema:
                        return None, problema
            return {"archivos": [str(ruta) for ruta in actuales]}, ""
        if tipo == "verificacion":
            if requiere_revision_pdf(item):
                return self._buscar_revision_pdf(item, referencias)
            for revision, hashes, datos in reversed(self.pruebas):
                if revision != self.revision or any(huella(ruta) != firma for ruta, firma in hashes.items()):
                    continue
                if "playwright" in item["texto"].casefold() and datos["modo"] != "playwright":
                    continue
                return datos, ""
            if "playwright" in item["texto"].casefold():
                return None, ("Falta evidencia Playwright vigente. Usa ejecutar con interprete=python, "
                              "verificacion=playwright y comando con la ruta del script guardado. "
                              "Imprime los resultados y termina con exit 0 solo si las comprobaciones pasan.")
            return None, "Falta ejecutar la prueba del paso después del último cambio relevante."
        if tipo == "apertura":
            for datos in reversed(self.aperturas):
                ruta = Path(datos["destino"])
                if not referencias or any(ruta.name.casefold() == Path(n).name.casefold() for n in referencias):
                    return datos, ""
            return None, "Falta abrir el destino de este paso."
        return None, "Indica el tipo del paso."

    def _buscar_revision_pdf(self, item, referencias):
        esperados = [n for n in referencias if Path(n).suffix.casefold() == ".pdf"]
        candidatos = [(ruta, firma, capturas) for (ruta, firma), capturas
                      in self.capturas_documentales.items()
                      if ruta.suffix.casefold() == ".pdf" and huella(ruta) == firma]
        if not esperados:
            if len(candidatos) != 1:
                return None, "Captura el PDF final con capturar_pagina e indica su ruta en el paso."
            esperados = [str(candidatos[0][0])]
        destinos, capturas_usadas = {}, []
        import pymupdf
        for nombre in esperados:
            ruta_solicitada, _ = resolver_seguro(nombre, permitir_raices=True)
            opciones = [(ruta, capturas) for ruta, _, capturas in candidatos
                        if ruta_solicitada == str(ruta) or (
                            len(Path(nombre).parts) == 1 and Path(nombre).name.casefold() == ruta.name.casefold())]
            if len(opciones) != 1:
                return None, f"Falta la revisión visual de la versión actual de {nombre} con capturar_pagina."
            ruta, capturas = opciones[0]
            with pymupdf.open(ruta) as pdf:
                paginas = range(1, pdf.page_count + 1)
                if revision_solo_portada(item["texto"]):
                    paginas = (1,)
            faltantes = [n for n in paginas if n not in capturas or not Path(capturas[n]).is_file()]
            if faltantes:
                return None, (f"Falta revisar o corregir las hojas {', '.join(map(str, faltantes))} de "
                              f"{ruta.name}. Usa capturar_pagina sobre ese PDF.")
            destinos[str(ruta)] = huella(ruta)
            capturas_usadas.extend(capturas[n] for n in paginas)
        return {"archivos": list(destinos), "firmas": destinos,
                "capturas": capturas_usadas, "modo": "visual_archivo"}, ""
