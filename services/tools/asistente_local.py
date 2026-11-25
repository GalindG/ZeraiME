"""Asistencia automática al modelo local (y soporte para API).

El modelo pequeño se olvida del plan, se repite y deja el código a medias.
Aquí viven, en funciones puras y testeables:
  - detección de olvido + recordatorio de estado (🧭)
  - verificación estática / con Piston (🩺)
  - recorte de duplicados de continuación
  - continuación acotada de bloques de código cortados
"""

import ast
import re


# ------------------------------------------------------------------ olvido

def necesita_recordatorio(num_turnos: int, chars_scratchpad: int,
                          herramientas_repetidas: int,
                          plan_pendientes: int = 0) -> bool:
    if num_turnos >= 4:
        return True
    if chars_scratchpad > 3000:
        return True
    if herramientas_repetidas >= 2:
        return True
    if plan_pendientes > 0 and num_turnos >= 3:
        return True
    return False


def construir_recordatorio(objetivo: str, plan_texto: str = "",
                           archivos_tocados=None, ultimo_resultado: str = "",
                           archivos_rotos=None) -> str:
    current = (objetivo or '(sin especificar)').split('\n\nPetición actual:\n', 1)[-1]
    partes = [f"RECORDATORIO DE ESTADO - Petición actual: {current[:400]}."]
    if plan_texto:
        partes.append(f"Plan:\n{plan_texto}")
    if archivos_rotos:
        partes.append("OJO: estos archivos quedaron INCOMPLETOS o CON ERRORES: "
                      + ", ".join(list(archivos_rotos)[:6])
                      + ". A esos SÍ debes reescribirlos COMPLETOS con la tool "
                        "crear (sobrescribe el archivo).")
    if archivos_tocados:
        partes.append("Archivos tocados: " + ", ".join(archivos_tocados[:10]))
        if not archivos_rotos:
            partes.append("El código de esos archivos YA está guardado: NO lo "
                          "vuelvas a escribir completo. Para cambiarlos usa la "
                          "tool editar con el fragmento exacto.")
    if ultimo_resultado:
        partes.append("Último resultado: " + ultimo_resultado[:300])
    partes.append("Prioriza la petición actual; ajusta el plan si sus pendientes ya no corresponden.")
    return "\n".join(partes)


def estado_transitorio(paso, limite, objetivo, plan, archivos, alerta=""):
    peticion = str(objetivo or "").split("Petición actual:\n", 1)[-1]
    partes = [f"[ESTADO · paso {paso}/{limite}]", f"Petición: {peticion[:700]}"]
    if plan.items:
        partes.append("Plan:\n" + plan.texto())
    resumen = " · ".join(f"{nombre} {tamano} B/{lineas} l" for nombre, tamano, lineas in archivos)
    if resumen:
        partes.append("Workspace: " + resumen)
    if alerta:
        partes.append("Alerta: " + alerta)
    return "\n".join(partes)


# ------------------------------------------------------------- verificación

def _llaves_balanceadas(codigo: str):
    """Conteo simple de llaves/frenillos/parentesis (ignora strings/comentarios)."""
    limpio = re.sub(r"//.*", "", codigo)
    limpio = re.sub(r"/\*.*?\*/", "", limpio, flags=re.DOTALL)
    limpio = re.sub(r'"(?:\\.|[^"\\])*"', '""', limpio)
    limpio = re.sub(r"'(?:\\.|[^'\\])*'", "''", limpio)
    pares = [("{", "}"), ("(", ")"), ("[", "]")]
    for ab, ce in pares:
        if limpio.count(ab) != limpio.count(ce):
            return False
    return True


def verificar_estatico(lenguaje: str, codigo: str):
    lenguaje = (lenguaje or "python").lower()
    if not codigo or not codigo.strip():
        return False, "El código está vacío."
    if lenguaje in ("py", "python"):
        try:
            ast.parse(codigo)
            return True, "Sintaxis Python correcta."
        except SyntaxError as e:
            return False, f"SyntaxError: {e.msg} (línea {e.lineno})"
        except Exception as e:
            return False, f"Error de sintaxis: {e}"
    if lenguaje == "json":
        import json as _json
        try:
            _json.loads(codigo)
            return True, "JSON válido."
        except Exception as e:
            return False, f"JSON inválido: {e}"
    if lenguaje == "xml":
        import xml.etree.ElementTree as _et
        try:
            _et.fromstring(codigo.strip())
            return True, "XML bien formado."
        except Exception as e:
            return False, f"XML mal formado: {e}"
    if lenguaje == "toml":
        try:
            import tomllib  # Python 3.11+
            tomllib.loads(codigo)
            return True, "TOML válido."
        except ImportError:
            return True, "TOML no verificado (sin tomllib)."
        except Exception as e:
            return False, f"TOML inválido: {e}"
    if lenguaje in ("yaml", "yml"):
        try:
            import yaml as _yaml
            _yaml.safe_load(codigo)
            return True, "YAML válido."
        except ImportError:
            return True, "YAML no verificado (sin pyyaml)."
        except Exception as e:
            return False, f"YAML inválido: {e}"
    if lenguaje == "sql":
        # Sin Piston no se ejecuta; validación mínima de estructura.
        if re.search(r"\b(select|insert|update|delete|create|alter|drop|"
                     r"with)\b", codigo, re.IGNORECASE):
            return True, "SQL con estructura reconocible (sin ejecutar)."
        return False, "El SQL no contiene ninguna sentencia reconocible."
    # Java/C/C++/C#/JS y similares: balance de llaves.
    if not _llaves_balanceadas(codigo):
        detalle = "Llaves desbalanceadas."
        try:
            from model.code_verifier import sugerir_ubicacion_llave_faltante
            pista = sugerir_ubicacion_llave_faltante(codigo)
            if pista:
                detalle += " " + pista
        except Exception:
            pass
        return False, detalle
    return True, "Estructura de llaves equilibrada (sin compilador)."


def verificar(lenguaje: str, codigo: str):
    """Node (JS) / Piston (sandbox real) / verificación estática."""
    if (lenguaje or "").lower() in ("javascript", "js"):
        # La ejecución de DOM necesita navegador real. Aquí solo sintaxis.
        try:
            from services.tools import verificador_js
            resultado = verificador_js.verificar_sintaxis_js(codigo)
            if resultado is not None:
                return resultado
        except Exception:
            pass
    try:
        from services.piston_launcher import piston_ya_listo
        if piston_ya_listo():
            from model.code_verifier import verificar_codigo
            salida = verificar_codigo(f"```{lenguaje}\n{codigo}\n```") or ""
            bajo = salida.lower()
            if "aviso del verificador" in bajo:
                # Lenguaje sin runtime en Piston (o fallo de Piston): NO es
                # un error del código → verificación estática.
                return verificar_estatico(lenguaje, codigo)
            ok = ("código de salida: 0" in bajo and "error" not in bajo
                  and "traceback" not in bajo and "stderr" not in bajo)
            return ok, salida[:1500]
    except Exception:
        pass
    return verificar_estatico(lenguaje, codigo)


# --------------------------------------------------- continuación del código

def cerca_abierta(texto: str) -> bool:
    return (texto or "").count("```") % 2 == 1


def recortar_duplicado(previo: str, continuacion: str, ultimas: int = 20) -> str:
    """Quita el prefijo de la continuación que repite el final de ``previo``."""
    lineas_prev = (previo or "").splitlines()[-ultimas:]
    lineas_cont = (continuacion or "").splitlines()
    for k in range(min(len(lineas_prev), len(lineas_cont)), 0, -1):
        if lineas_prev[-k:] == lineas_cont[:k]:
            return "\n".join(lineas_cont[k:])
    return continuacion


def lineas_nuevas(previo: str, continuacion: str) -> int:
    base = set((previo or "").splitlines()[-60:])
    return sum(1 for ln in (continuacion or "").splitlines()
               if ln.strip() and ln not in base)


def completar_codigo(texto: str, generar_continuacion, debe_detenerse=None,
                     emitir=None, max_rondas=3) -> str:
    """Continuación acotada hasta cerrar la cerca o que el usuario pare.

    ``generar_continuacion(ancla) -> str`` produce la continuación. Además del límite de rondas,
    el anti-bucle: si una ronda aporta ~0 líneas nuevas, se
    detiene con aviso.
    """
    def _emitir(ev):
        if emitir:
            try:
                emitir(ev)
            except Exception:
                pass

    texto = texto or ""
    rondas = 0
    while cerca_abierta(texto):
        if debe_detenerse and debe_detenerse():
            break
        if max_rondas is not None and rondas >= max_rondas:
            break
        ancla = "\n".join(texto.splitlines()[-20:])
        try:
            cont = generar_continuacion(ancla) or ""
        except Exception:
            # Si el usuario abortó, la generación en vuelo falla: parada silenciosa.
            break
        if not cont.strip():
            break
        cont = recortar_duplicado(texto, cont)
        if lineas_nuevas(texto, cont) <= 0:
            _emitir({"tipo": "aviso",
                     "texto": "🔁 El modelo se repitió, detenlo o reformula"})
            break
        texto = texto + ("\n" if not texto.endswith("\n") else "") + cont
        rondas += 1
    return texto
