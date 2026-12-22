"""Entregas nuevas de un archivo cuando el usuario especifica nombre y formato."""
from pathlib import Path
import re
import os
import shutil
import subprocess
import tempfile

from services.chat_rapido import normalizar
from services.run_context import actual, comprobar
from services.tools import cache_proyecto

LENGUAJE = {"rs": "rust", "go": "go", "html": "html", "py": "python", "js": "javascript"}


def completar_patrones(codigo, error):
    """Añade comodín final solo en las ramas señaladas por rustc (tupla 3 vs 2)."""
    lineas = codigo.splitlines(keepends=True)
    for bloque_error in error.split("error[E0308]:")[1:]:
        bloque_error = bloque_error.split("\nerror", 1)[0]
        if "expected a tuple with 3 elements, found one with 2 elements" not in bloque_error:
            continue
        marca = re.search(r"--> main\.rs:(\d+):\d+", bloque_error)
        if not marca:
            continue
        i = int(marca[1]) - 1
        if 0 <= i < len(lineas):
            lineas[i] = re.sub(
                r'^(\s*\("[^"\n]+",\s*Ok\(\w+\))\)(?=\s*(?:if\b|=>))',
                r'\1, _)', lineas[i])
    return "".join(lineas)


def ajustar_claves(codigo, error):
    """Corrige referencias dobles solo en la columna que rustc señala como clave."""
    lineas = codigo.splitlines(keepends=True)
    for bloque_error in error.split("error[E0277]:")[1:]:
        if "String: Borrow<&str>" not in bloque_error.splitlines()[0]:
            continue
        marca = re.search(r"--> main\.rs:(\d+):(\d+)", bloque_error)
        if not marca:
            continue
        fila, col = int(marca[1])-1, int(marca[2])-1
        if not 0 <= fila < len(lineas):
            continue
        linea = lineas[fila]
        if "Index<&&str>" in bloque_error.split("\nerror",1)[0]:
            expresion = re.match(r"\w+\[\s*(\w+)\]", linea[col:])
            if expresion:
                col += expresion.start(1)
        if (re.search(r"(?:\.get(?:_mut)?\(|\[)\s*$", linea[:col]) and
                re.match(r"[a-zA-Z_]\w*\s*[\])]", linea[col:])):
            lineas[fila] = linea[:col] + "*" + linea[col:]
    return "".join(lineas)


def comprobar_rust(codigo, compilador):
    """Valida con rustc sin ejecutar el programa. Conserva el original si no mejora."""
    with tempfile.TemporaryDirectory(prefix="ZeraiME-rust-") as td:
        def diagnostico(texto):
            comprobar()
            Path(td, "main.rs").write_text(texto, encoding="utf8")
            entorno = os.environ.copy()
            binario = Path(compilador).resolve()
            enlazador = binario.parents[1] / "lib/rustlib/x86_64-pc-windows-gnu/bin"
            if os.name == "nt" and enlazador.is_dir():
                entorno["PATH"] = os.pathsep.join((str(binario.parent), str(enlazador), entorno["PATH"]))
            resultado = subprocess.run(
                [compilador, "--edition=2021", "main.rs"],
                env=entorno, cwd=td, capture_output=True, text=True, encoding="utf8", errors="replace",
                timeout=30, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if not resultado.returncode:
                return ""
            inicio = re.search(r"(?m)^error(?:\[|:)", resultado.stderr)
            return resultado.stderr[inicio.start():] if inicio else resultado.stderr
        error = diagnostico(codigo)
        for _ in range(4):
            candidato = ajustar_claves(completar_patrones(codigo, error), error)
            if "E0308" in error and "&String" in error and "&str" in error:
                def ajustar(m):
                    valor = m[2]
                    return m[1] + valor.removeprefix("&") + ".as_str()" + m[3]
                candidato = re.sub(
                    r'(\bmatch\s+(?:\(\s*)?)(&?[A-Za-z_]\w*(?:\[\d+\])?)(\s*(?:,|\{(?=\s*")))',
                    ajustar, candidato)
            if candidato == codigo:
                break
            fallo = diagnostico(candidato)
            if not fallo:
                return candidato, ""
            if fallo.count("error[") >= error.count("error["):
                break
            codigo, error = candidato, fallo
        return codigo, error


def buscar_rustc():
    ruta = shutil.which("rustc")
    if ruta:
        return ruta
    if os.name == "nt" and os.environ.get("LOCALAPPDATA"):
        portable = Path(os.environ["LOCALAPPDATA"], "ZeraiME", "rust-portable", "bin", "rustc.exe")
        if portable.is_file():
            return str(portable)


def reparar_rust(fuente, rustc, prompt, generar, remoto, traza):
    """Recompila cada cambio. Descarta ciclos y conserva la mejor versión."""
    mejor, error = comprobar_rust(fuente, rustc)
    vistos = {fuente, mejor}
    def cantidad(texto):
        return len(re.findall(r"(?m)^error(?:\[|:)", texto))
    intento = 0
    estancado = 0
    diagnosticos = set()
    while error and estancado < 3:
        comprobar()
        intento += 1
        diagnosticos.add(tuple(re.findall(r"(?m)^error.*", error)))
        if traza:
            traza({"tipo": "aviso", "texto": f"Corrigiendo y verificando Rust · intento {intento}"})
        instruccion = (prompt + "\nDevuelve el archivo corregido completo. Conserva sus funciones. "
                       "Resuelve el primer error de rustc antes de los demás. "
                       "Si los tipos no coinciden, simplifica el match y separa el parseo.")
        material = "Diagnóstico rustc:\n" + error[:1800] + "\nCódigo:\n" + mejor
        if estancado == 1:
            instruccion += " La solución anterior no funcionó. Reescribe la sección defectuosa con tipos explícitos."
        elif estancado:
            instruccion += " Cambia de estrategia. Reimplementa el programa desde cero usando solo std."
            material = error[:1000]
        continuar = not estancado and "unclosed delimiter" in error
        if continuar:
            instruccion = ("El archivo se cortó. Devuelve solo la continuación en un bloque rust. "
                           "Empieza en la línea siguiente a la última, cierra los bloques abiertos "
                           "y añade las funciones que falten. No repitas el prefijo.\n" + prompt.split("Responde únicamente")[0])
        candidato = bloque(generar(instruccion, material, remoto), "rs")
        if continuar and candidato and "fn main(" not in candidato:
            candidato = mejor.rstrip() + "\n" + candidato
        if not candidato or candidato in vistos:
            estancado += 1
            continue
        vistos.add(candidato)
        candidato, nuevo = comprobar_rust(candidato, rustc)
        if not nuevo:
            return candidato, ""
        firma = tuple(re.findall(r"(?m)^error.*", nuevo))
        if cantidad(nuevo) > cantidad(error) or firma in diagnosticos:
            estancado += 1
            continue
        estancado = 0 if cantidad(nuevo) < cantidad(error) else estancado + 1
        mejor, error = candidato, nuevo
    if error:
        mejor, error = reparar_por_lineas(mejor, error, rustc, generar, remoto, traza)
    return mejor, error


def reparar_por_lineas(codigo, error, rustc, generar, remoto, traza):
    """El agente de código edita únicamente la sentencia marcada, sin regenerar todo."""
    firmas = set()
    while error:
        comprobar()
        marca = re.search(r"--> main\.rs:(\d+):\d+", error)
        if not marca:
            break
        i = int(marca[1]) - 1
        lineas = codigo.splitlines()
        if not 0 <= i < len(lineas):
            break
        firma = (i, error.splitlines()[0])
        if firma in firmas:
            break
        firmas.add(firma)
        if traza:
            traza({"tipo": "aviso", "texto": f"Revisando Rust en la línea {i+1}"})
        contexto = "\n".join(f"{n+1}: {lineas[n]}" for n in range(max(0,i-16), min(len(lineas), i+10)))
        orden = (f"Corrige solo la línea {i+1} de Rust. Responde con un bloque rust que "
                 "contenga únicamente la línea corregida, sin numeración. Mantén el comportamiento.")
        parche = bloque(generar(orden, error[:1700] + "\n" + contexto, remoto), "rs").strip()
        parche = re.sub(rf"^{i+1}\s*[:|]\s*", "", parche)
        if not parche or "\n" in parche or parche == lineas[i].strip():
            break
        lineas[i] = re.match(r"\s*", lineas[i])[0] + parche
        candidato, fallo = comprobar_rust("\n".join(lineas) + "\n", rustc)
        if fallo and fallo.count("error[") > error.count("error["):
            break
        codigo, error = candidato, fallo
    return codigo, error


def bloque(respuesta, ext):
    bloques = re.findall(r"^ *\x60{3}([\w+-]*)[^\n]*\n(.*?)^ *\x60{3}[ \t]*$", respuesta, re.M | re.S)
    for etiqueta, contenido in bloques:
        if etiqueta.lower() in ("", ext, LENGUAJE[ext]) and contenido.strip():
            return contenido.strip() + "\n"
    return ""


def acciones_vacias(html):
    """Localiza manejadores vacíos, incluso cuando solo hay comentarios TODO."""
    eventos = []
    for js in re.findall(r"<script\b[^>]*>(.*?)</script\s*>", html, re.I | re.S):
        for match in re.finditer(
            r"""(?:addEventListener\s*\(\s*['"]([\w:-]+)['"]\s*,|\.(on\w+)\s*=)\s*"""
            r"""(?:async\s+)?(?:function\s*\w*\s*\([^)]*\)|(?:\([^)]*\)|\w+)\s*=>)"""
            r"""\s*\{(?:\s|//[^\n]*|/\*.*?\*/)*\}""", js, re.S):
            receptor = js[max(0,match.start()-60):match.start()].strip().splitlines()
            eventos.append((receptor[-1] if receptor else "") + (match[1] or match[2]))
    return eventos


def reparar_html(fuente, generar, remoto, traza):
    # Editar el script conserva el marcado y el CSS. No se ejecuta JS generado aquí.
    def corregir(m):
        js = m[2]
        fallos = acciones_vacias(m[0])
        if not fallos or len(js)>10000:
            return m[0]
        comprobar()
        if traza:
            traza({"tipo":"aviso","texto":f"Completando {len(fallos)} controles sin acción…"})
        orden = ("Devuelve solo un bloque javascript con el script completo. Mantén los IDs y las "
                 "funciones existentes. Implementa los eventos aún vacíos, sin comentarios de relleno. "
                 "Sin eval, importaciones ni nuevos servicios de red. Controles: " + ", ".join(fallos[:12]))
        cuerpo = re.sub(r"<(?:style|script)\b[^>]*>.*?</(?:style|script)>", "", fuente, flags=re.S|re.I)
        nuevo = bloque(generar(orden, cuerpo[:3800]+"\n"+js, remoto), "js")
        if (not nuevo or "</script" in nuevo.lower() or
                nuevo.count("addEventListener") < js.count("addEventListener") or
                re.search(r"\b(?:eval|Function)\s*\(", nuevo)):
            return m[0]
        candidato = m[1]+nuevo+m[3]
        return candidato if len(acciones_vacias(candidato)) < len(fallos) else m[0]

    if not acciones_vacias(fuente):
        return fuente
    for _ in range(3):
        anterior = fuente
        fuente = re.sub(r"(<script\s*>)(.*?)(</script\s*>)", corregir, fuente, flags=re.I|re.S)
        if anterior == fuente or not acciones_vacias(fuente):
            break
    return fuente


def intentar(texto, config, permiso, generar, traza):
    from services import documento_web as web
    s = normalizar(texto)
    if actual() and re.search(r"\b(?:html?|diseno|estilo|apariencia|redisena|bonit[oa])\b",s):
        resuelto = web.resolver(texto,Path(actual().workspace),permiso,traza)
        if resuelto is not None:
            return resuelto
    objetivo = re.findall(r"(?<![\w./\\-])([\w-]+\.(?:rs|html|go|py|js))\b", texto, re.I)
    if not re.search(r"\b(un solo archivo|un unico archivo|archivo independiente)\b", s):
        if not web.peticion_web(s) or len(set(objetivo))>1 or re.search(r"[/\\]|\.(?!html\b)[a-z]+\b",texto,re.I):
            return None
        if not objetivo:
            objetivo = ["index.html"]
            if (Path(actual().workspace)/objetivo[0]).exists():
                return "Ya existe index.html. Indica si quieres editarlo o elige un nombre para la nueva página."
    # Una referencia como «sirve index.html» no es una segunda salida.
    explicitos = re.findall(
        r"\b(?:un (?:solo|[uú]nico) archivo|archivo independiente)(?: llamado| de nombre)?"
        r"\s+[\x60\"'«]?([\w-]+\.(?:rs|html|go|py|js))\b(?![/\\])", texto, re.I)
    if len(explicitos) == 1:
        nombre = explicitos[0]
    elif len(set(objetivo)) == 1:
        nombre = objetivo[0]
    else:
        return None
    ext = nombre.rsplit(".", 1)[1].lower()
    root = Path(actual().workspace)
    ruta = root / nombre
    if (ext == "rs" and config.get("modo_motor") == "Local" and not config.get("_revision_api")
            and re.search(r"\b(corrige|repara)\b", s) and re.search(r"\b(pruebas|tests)\b",s)
            and not re.search(r"\bsin (pruebas|terminal|ejecutar|tests)\b",s)
            and ruta.is_file() and not ruta.is_symlink() and ruta.stat().st_size < 24000):
        from services.pruebas_rust import contrato, revisar
        from utils.atomic_store import escribir_texto
        rustc = buscar_rustc()
        if not rustc or not permiso:
            return None
        if not permiso("editar archivo", {"ruta":str(ruta)}) or not permiso("probar Rust en WASI", {"ruta":str(ruta),"compilador":rustc}):
            return "Conservé el archivo sin cambios."
        try:
            original = ruta.read_bytes()
            codigo = original.decode("utf8").replace("\r\n","\n")
            if "#[test]" not in codigo:
                return None
            final, informe = revisar(codigo,rustc,texto,generar,False,traza,contrato(root))
            if final == codigo:
                return informe + " No modifiqué el archivo."
            comprobar()
            if ruta.is_symlink() or ruta.read_bytes() != original:
                return "El archivo cambió durante las pruebas. Conservé los cambios externos."
            escribir_texto(ruta,final)
            cache_proyecto.registrar_archivo_sesion(nombre)
            return f"Guardé {nombre}. {informe}"
        except (ImportError, OSError, ValueError, subprocess.TimeoutExpired):
            return "No pude completar la revisión de Rust en WASI."
    if ruta.exists() or ruta.is_symlink():
        return None
    material = ""
    remoto = bool(config.get("_revision_api"))
    adaptar = ext == "html" and re.search(r"\b(anadele|agregale|misma|mismo|dale|mejora)\b", s)
    if remoto or adaptar:
        # Solo compartir los archivos de código de esta sesión que el usuario aprueba.
        previos = cache_proyecto.cargar_mensajes_sesion(actual().session_id)
        if config.get("_archivo_base") == "main.rs":
            previos = [{"rol":"ia","canal":"tecnico","texto":"Guardé main.rs"}]
        for m in reversed(previos):
            if m.get("rol") != "ia" or m.get("canal") != "tecnico":
                continue
            for previo in re.findall(r"Guardé ([\w-]+\.(?:rs|py|go|js|html))\b", m.get("texto", "")):
                fuente = root / previo
                if fuente.is_file() and not fuente.is_symlink() and fuente.stat().st_size < 24000:
                    if (remoto or config.get("modo_motor") == "API") and (
                            not permiso or not permiso("compartir código con API", {"archivo": str(fuente)})):
                        return "No se compartió el archivo con la API."
                    material = fuente.read_text(encoding="utf8")
                    break
            if material:
                break
        if remoto and not material:
            return "No encontré una entrega previa de esta sesión para adaptar. Selecciona el archivo de origen."
    if not permiso or not permiso("crear archivo", {"ruta": str(ruta)}):
        return "Creación cancelada."
    if traza:
        traza({"tipo": "aviso", "texto": f"Preparando {nombre} con {'API' if remoto or config.get('modo_api_codigo') and config.get('modo_motor') != 'Híbrido' else 'Ollama'}…"})
    prompt = (texto + "\nResponde únicamente con un bloque Markdown de " + LENGUAJE[ext] +
              " que contenga el archivo completo, sin pasos de instalación ni explicaciones. "
              "No incluyas rutas de mi equipo. Sin dependencias externas. Usa solo la biblioteca estándar.")
    from services.politica_pruebas import indicacion, solicitaron_pruebas
    prompt += " " + indicacion(texto)
    if ext == "rs":
        prompt += (" Rust edition 2021. Incluye fn main. Usa tipos explícitos cuando haya ambigüedad. "
                   "Prefiere funciones pequeñas con estado compartido explícito. Respeta exactamente el "
                   "formato de entrada y salida.")
    colores = []
    if "fondo de pantalla" in s:
        from services.image_vision import paleta_fondo
        colores = paleta_fondo()
        if colores and ((not remoto and config.get("modo_motor") != "API") or permiso("compartir paleta con API", {"colores": colores})):
            prompt += " Usa estos colores del fondo de pantalla con texto de alto contraste: " + ", ".join(colores)
        else:
            colores = []
            prompt += " No hay paleta disponible. Usa el estilo alternativo sin afirmar que viste el escritorio."
    if ext == "html":
        from services.banco_visual import referencia
        informacion=web.informativo(s)
        if informacion:
            prompt += (" Es una página informativa estática. El banco local se encarga del estilo. "
                       "Escribe HTML semántico completo, con título, main, h1 y secciones con h2. "
                       "Sin CSS, sin formularios, sin botones, sin JavaScript. Solo contenido relevante y preciso. "
                       "Evita inventar datos. Si se pide un gráfico usa SVG integrado.")
        else:
            prompt += "\n" + referencia(texto)
        prompt += (" No uses imágenes o recursos inexistentes. Si faltan recursos usa SVG integrado o CSS."
                   " Entrega contenido sustancial en el idioma pedido sin marcadores de relleno.")
        if not informacion:
            prompt += (" HTML sin dependencias remotas. Solo conecta con servicios pedidos por el usuario. Implementa la interacción en JavaScript "
                   "sin eval ni Function. Sé compacto y termina el documento. "
                   "Implementa todas las acciones, sin comentarios TODO ni funciones vacías. "
                   "Usa una misma función para teclado y botones con la misma acción. "
                   "Muestra errores de entrada de forma visible y permite recuperarse. "
                   "No repitas el archivo de referencia ni incluyas explicaciones.")
    propuesta = generar(prompt, material, remoto)
    fuente = bloque(propuesta, ext)
    componente = False
    aviso = ""
    from services import banco_texto
    if ext == "html":
        for _ in range(2):
            try:
                web.validar_entrega(fuente,informacion)
                break
            except ValueError as exc:
                comprobar()
                if traza:
                    traza({"tipo":"aviso","texto":f"Revisando el documento antes de escribir. {exc}"})
                fuente = bloque(generar(prompt+"\nCorrige este problema: "+str(exc),fuente[:4500],remoto),ext)
        try:
            web.validar_entrega(fuente,informacion)
        except ValueError:
            fuente = ""
        if not re.search(r"<html\b",fuente,re.I):
            fuente = ""
        fuente = reparar_html(fuente, generar, remoto, traza)
        if banco_texto.contrato_editor(s):
            fallos = banco_texto.defectos_editor(fuente) + acciones_vacias(fuente)
            if fallos:
                aviso = "Reemplacé los controles incompletos con el editor del banco local. Faltaba verificar " + ", ".join(fallos[:5]) + "."
                if traza:
                    traza({"tipo":"aviso", "texto":aviso})
                fuente = banco_texto.editor(texto, propuesta, colores)
        if material and re.search(r"<(?:html|style)\b", material, re.I) and not web.diseno_propio(texto):
            from services.banco_visual import insertar
            fuente = insertar(fuente,texto,colores)
        else:
            fuente = web.aplicar(fuente,texto,root=root,colores=colores)
        if ("calculadora" in s and "cientific" in s and "sin componentes" not in s
                and (not all(k in fuente for k in ("keydown", "sin", "sqrt", "Enter", "Escape"))
                     or re.search(r"\b(?:eval|Function)\s*\(", fuente))):
            from services.teclado_cientifico import montar
            fuente = montar(texto, propuesta, colores)
            componente = True
    puerto = banco_texto.puerto_stats(texto) if ext == "rs" else None
    if not fuente and puerto:
        fuente = banco_texto.servidor(puerto)
        aviso = "El modelo no completó el archivo. Reconstruí el servidor HTTP con el banco local."
    if not fuente:
        return "La respuesta no contenía un archivo completo. No se escribió contenido parcial."
    estado = ("Usé el teclado científico del banco local con soporte para botones y teclado."
              if componente else "Archivo generado sin ejecutar.")
    if ext == "html" and acciones_vacias(fuente):
        estado = "La revisión encontró controles sin implementar. Conservé la interfaz para seguir editándola."
    rustc = buscar_rustc() if ext == "rs" else None
    if rustc and "sin terminal" not in s and permiso("comprobar Rust", {"ruta": str(ruta), "compilador": rustc}):
        try:
            original = fuente
            if "calculadora" in s:
                from services.control_entrega import completar_alias
                fuente = completar_alias(fuente)
            fuente, error = reparar_rust(fuente, rustc, prompt, generar, remoto, traza)
            if puerto and (error or not all(x in fuente for x in (
                    "read_exact", "BufReader", "Content-Length", "split_whitespace", ".chars()",
                    ".lines()", "std::fs::read", "/stats", "index.html", f"127.0.0.1:{puerto}"))):
                aviso = "Reconstruí el servidor HTTP con el banco local para cumplir el contrato de /stats."
                if traza:
                    traza({"tipo":"aviso", "texto":aviso})
                fuente, error = comprobar_rust(banco_texto.servidor(puerto), rustc)
            if error:
                comprobar()
                with tempfile.NamedTemporaryFile(mode="w", encoding="utf8", suffix=".rs.txt",
                                                 prefix="ZeraiME-borrador-", delete=False) as archivo:
                    archivo.write(fuente)
                return (f"No pude validar {nombre} tras la reparación. Conservé el borrador en "
                        f"{archivo.name} sin instalarlo en el proyecto.")
            estado = ("Corregí el código y volví a comprobarlo. " if original != fuente else "")
            estado += "Compilé el programa con Rust."
        except (OSError, subprocess.TimeoutExpired):
            return "No pude completar la comprobación con rustc. No se creó el archivo del proyecto."
    probar = solicitaron_pruebas(texto)
    if (ext == "rs" and rustc and "Compilé" in estado and not puerto and
            not ("calculadora" in s and "cientific" in s) and
            "sin pruebas" not in s and "sin ejecutar" not in s and
            (probar or "#[test]" in fuente) and
            permiso("probar Rust en WASI", {"ruta":str(ruta), "compilador":rustc})):
        from services.pruebas_rust import contrato, revisar as revisar_rust
        try:
            caso = contrato(root) if config.get("modo_motor") == "Local" else None
            fuente, informe = revisar_rust(fuente, rustc, texto, generar, remoto, traza, caso)
            estado += " " + informe
        except (ImportError, OSError, ValueError, subprocess.TimeoutExpired):
            estado += " No se pudieron ejecutar las pruebas unitarias en WASI."
    if (ext=="html" and not componente and "sin pruebas" not in s and "sin ejecutar" not in s
            and "sin terminal" not in s and "calculadora" not in s and not banco_texto.contrato_editor(s)
            and re.search(r"<script\b",fuente,re.I) and config.get("modo_motor")=="Local"
            and permiso("probar interfaz web",{"ruta":str(ruta),"pruebas":str(root/"tests"),
                "accion":"Probar botones en navegador aislado sin red y corregir JavaScript con Ollama"})):
        from services.pruebas_web import revisar
        try:
            from playwright.sync_api import Error as ErrorNavegador
            try:
                fuente, estado = revisar(root,fuente,texto,generar,remoto,traza,"visible" in s)
            except ErrorNavegador as exc:
                estado = "No se completó la prueba del navegador. "+str(exc).splitlines()[0]
        except (ImportError,OSError,ValueError) as exc:
            estado = "No se completaron las pruebas web. "+str(exc).splitlines()[0]
    if (puerto and "Compilé" in estado and "sin pruebas" not in s and
            fuente == banco_texto.servidor(puerto) and (root/"index.html").is_file()
            and permiso("probar editor local", {"ruta":str(ruta), "puerto":puerto,
                        "salidas":"tests/ y BlocAero", "accion":"Ejecutar servidor del banco y Playwright"})):
        try:
            if traza:
                traza({"tipo":"aviso","texto":"Probando el editor con Rust y navegador local…"})
            informe = banco_texto.verificar(root, fuente, puerto, rustc, "visible" in s)
            if informe:
                estado += " " + informe
                for archivo in ("prueba_visual.py","prueba_visual.png","resultado.txt"):
                    cache_proyecto.registrar_archivo_sesion("tests/"+archivo)
            else:
                estado += " Omití la prueba automática porque el editor no coincide con el componente revisado o ya existe la carpeta tests."
        except (OSError, subprocess.SubprocessError) as exc:
            estado += " No se completó la prueba visual."
            if traza:
                traza({"tipo":"aviso","texto":str(getattr(exc, "stderr", "") or exc)[-500:]})
    if ((probar or (ext=="html" and config.get("_pruebas_entrega"))) and "calculadora" in s and "cientific" in s and "sin terminal" not in s
            and "sin pruebas" not in s and ((ext == "rs" and rustc and "Compilé" in estado)
                                           or (ext == "html" and "sin componentes" not in s))):
        from services.teclado_cientifico import montar
        from services.control_entrega import comprobar_entrega
        fuente, pruebas = comprobar_entrega(
            root, nombre, fuente, prompt, generar, remoto, permiso, traza, rustc,
            lambda: montar(texto, propuesta, colores), generar_casos=probar)
        if pruebas.startswith("Pasaron ") and estado == "Archivo generado sin ejecutar.":
            estado = pruebas
        else:
            estado += " " + pruebas
    if (ext in ("py","go","js","rs") and not puerto and not remoto
            and config.get("modo_motor") in ("Local","Híbrido")
            and not re.search(r"\bsin (terminal|pruebas|tests|ejecutar|docker)\b",s)
            and "Pasaron " not in estado and permiso("verificar en Docker",{"ruta":str(ruta),"red":False})):
        from services.revision_aislada import revisar
        revisada, resultado = revisar(root,nombre,fuente,texto,generar,traza)
        if resultado:
            if revisada != fuente or estado == "Archivo generado sin ejecutar.":
                estado = resultado
            else:
                estado += " " + resultado
            fuente = revisada
    comprobar()
    with ruta.open("x", encoding="utf8") as destino:
        destino.write(fuente)
    cache_proyecto.registrar_archivo_sesion(nombre)
    if "Pasaron " in estado and "calculadora" in s and "cientific" in s:
        for adicional in ("tests/casos.json", "tests/probar_calculadora.py"):
            cache_proyecto.registrar_archivo_sesion(adicional)
    if traza:
        traza({"tipo": "archivo", "nombre": nombre, "ruta": str(ruta)})
    return f"Guardé {nombre} en la carpeta del proyecto. {aviso} {estado}".replace(".  ", ". ")
