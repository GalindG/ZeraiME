"""Datos del equipo y enrutamiento del chat sin una inferencia previa."""
from datetime import datetime
import re
import threading
import time
import unicodedata

_lock = threading.Lock()
_clima = (0, "")


def normalizar(texto):
    base = unicodedata.normalize("NFKD", str(texto or "").casefold())
    return " ".join(re.findall(r"[a-z0-9]+", "".join(c for c in base if not unicodedata.combining(c))))


def datos(texto, clima, ubicacion, ahora=None):
    frase = normalizar(texto)
    palabras = set(frase.split())
    if not palabras or len(frase.split()) > 24:
        return None
    permitidas = set(("hola hey oye zerai zeraime por favor porfa dime dame puedes podrias decirme darme "
                      "sabes me dices das muestra muestrame consulta quiero saber necesito averigua "
                      "que cual como donde es esta hace estamos estoy estoy ubicado ubicada hay tengo tenemos "
                      "y e tambien ahora actual actualmente aqui hoy de del en a la las el los mi nuestra local "
                      "hora horas ora oras tiempo clima temperatura grados cuantos cuanta fecha dia ubicacion "
                      "ciudad lugar posicion son se encuentra hace mismo marca hay ahorita").split())
    if palabras - permitidas:
        return None
    hora = bool(palabras & {"hora", "horas", "ora", "oras"})
    fecha = "fecha" in palabras or ("dia" in palabras and "que" in palabras)
    lugar = bool(palabras & {"ubicacion", "posicion", "ciudad", "lugar"}) or "donde" in palabras
    tiempo = bool(palabras & {"clima", "temperatura", "grados"}) or "tiempo hace" in frase
    if not any((hora, fecha, lugar, tiempo)):
        return None
    if "dia" in palabras and not fecha and not hora and not tiempo:
        return None
    partes = []
    if tiempo:
        global _clima
        with _lock:
            if time.monotonic() >= _clima[0] or not _clima[1]:
                valor = clima() or ""
                _clima = (time.monotonic() + 180, valor)
            valor = _clima[1]
        temp = re.search(r"(-?\d+(?:[.,]\d+)?)\s*°\s*C\b", valor, re.I)
    if lugar:
        lugar_actual = ubicacion() or {}
        ciudad = ", ".join(dict.fromkeys(str(lugar_actual[k]) for k in ("ciudad", "region", "pais")
                                         if lugar_actual.get(k)))
    instante = ahora or datetime.now()
    if hora:
        partes.append(f"{instante.hour % 12 or 12}:{instante.minute:02d} " + ("PM" if instante.hour >= 12 else "AM"))
    if tiempo:
        if temp:
            grados = re.sub(r"[.,]0+$", "", temp[1]) + " °C"
            if hora:
                partes[0] += " a " + grados
            else:
                partes.append(grados)
        else:
            partes.append("Clima no disponible")
    if fecha:
        partes.append(instante.strftime("%d/%m/%Y"))
    if lugar:
        partes.append(ciudad or "Ubicación no disponible")
    return " · ".join(partes)


def gesto(texto, mensaje=""):
    palabras = normalizar(texto).split()
    principio = " ".join(palabras[:10])
    if re.search(r"\b(hola|hey|buenos dias|buenas tardes|buenas noches|bienvenid[oa]|que gusto)\b", principio):
        return "saludar"
    if len(palabras) <= 55 and re.match(r"^(hola|hey|buenas|buenos dias)\b", normalizar(mensaje)):
        return "saludar"
    return None


def social(texto):
    return bool(re.match(r"^(hola|hey|buenos dias|buenas|que tal|como estas|como te va|gracias)\b",
                         normalizar(texto))) and len(texto.split()) <= 14


def conversacion(texto, mensaje):
    """Conservar la voz del personaje y ocultar acotaciones en el chat normal."""
    if not social(mensaje) or "\x60\x60\x60" in texto:
        return texto
    limpio = re.sub(r"(?s)\*[^*]{1,320}\*|\([^()\n]{1,180}\)", "", texto).strip()
    limpio = re.split(r"\n\s*\n", limpio, maxsplit=1)[0].strip()
    limite = 1 if "una frase" in normalizar(mensaje) else 2
    return " ".join(re.split(r"(?<=[.!?])\s+", limpio)[:limite]).strip()


def ruta(texto, anterior="", automatico=False):
    s = normalizar(texto)
    if anterior == "constructor" and re.search(
            r"^(?:(?:o sea|osea|pero|pues|por favor|porfa|ahora|y|no te detengas)[ ,:]+)*"
            r"(?:continua|continualo|terminalo|termina el proyecto|retomalo|corrigelo|completalo|arreglalo)\b", s
            ) and not re.search(r"\b(?:historia|cuento|relato|conversacion|roleplay)\b", s):
        return "constructor"
    if (re.search(r"\b(?:html?|css|js|py|rs|java|go)\b",s) or anterior=="constructor") and re.search(
            r"\b(dale|ponle|edita|redisena|mejora|mejoralo|cambia|cambiale|aplica|hazlo|borralo|eliminalo|borra|elimina|aplicale)\b",s
            ) and not re.search(r"\b(excel|xlsx|ordena|organiza|abre|navegador)\b",s):
        return "constructor"
    if ((anterior in ("simple", "constructor") or re.search(r"\b(codigos?|proyecto|programa|rust|html)\b", s))
            and re.search(r"\b(archivos|carpeta|proyecto|escritorio)\b", s)
            and re.search(r"\b(crea|creame|guarda|genera|generame|pon|haz|hazme|exporta|mueve|copia)\b", s)
            and not re.search(r"\b(organiza|ordena|excel|xlsx|abre)\b", s)):
        return "constructor"
    if re.search(r"\b(excel|xlsx|carpeta|abre|navegador|notepad)\b", s) and not re.search(
            r"\b(script|programa en|codigo para|aplicacion que)\b", s):
        return "chat"
    accion = re.search(r"\b(haz|hazme|crea|creame|escribe|escribeme|genera|generame|construye|programa|"
                       r"implementa|desarrolla|corrige|repara|arregla|depura|refactoriza|modifica|disena|programame)\b", s)
    tecnica = re.search(r"\b(programa|software|script|aplicacion|app|pagina web|sitio web|calculadora|"
                        r"codigo|funcion|proyecto|backend|frontend|rust|python|golang|html|javascript|typescript|"
                        r"java|css|compilacion|repositorio|pruebas unitarias)\b", s)
    if accion and tecnica:
        return "constructor"
    if anterior == "constructor" and re.search(
            r"^(ahora |y |por favor )*(agrega|agregale|anade|anadele|mejora|ponle|cambiale|modifica|"
            r"arregla|corrige|hazlo|dale|prueba|compila|aplica)\b", s):
        return "constructor"
    if automatico and tecnica and re.search(r"\b(explica|como|ejemplo|revisa|analiza)\b", s):
        return "simple"
    return "chat"
