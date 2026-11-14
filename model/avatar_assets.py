"""Lectura e importación de avatares con un presupuesto de cuadros y píxeles."""
import json
from pathlib import Path
import re
import shutil
import tempfile

from PIL import Image

from utils.atomic_store import escribir_json


MAX_CUADROS = 48
MAX_BYTES = 16 * 1024 * 1024
MAX_PIXELES = 4_000_000
UMBRAL_ALFA_POR_DEFECTO = 128
INCLUIDO = Path(__file__).resolve().parents[1] / "resources" / "avatars" / "Zerai_Mini"


def manifest(carpeta):
    path = Path(carpeta) / "avatar.json"
    if not path.is_file():
        return None
    if path.stat().st_size > 64 * 1024:
        raise ValueError("El manifiesto del avatar es demasiado grande.")
    datos = json.loads(path.read_text(encoding="utf-8"))
    if datos.get("version") != 1 or datos.get("tipo") not in ("atlas", "gif", "sprites"):
        raise ValueError("Formato de avatar desconocido.")
    return datos


def _ruta(carpeta, nombre):
    base = Path(carpeta).resolve()
    ruta = (base / nombre).resolve()
    if not ruta.is_relative_to(base) or not ruta.is_file() or ruta.stat().st_size > MAX_BYTES:
        raise ValueError("Archivo de avatar no válido.")
    return ruta


def _abrir(ruta):
    imagen = Image.open(ruta)
    if imagen.width * imagen.height > MAX_PIXELES:
        imagen.close()
        raise ValueError("La imagen del avatar supera el límite de píxeles.")
    return imagen


def cargar_cuadros(carpeta, datos, accion, tamano, lado="derecha"):
    """Cada cuadro se compone en un lienzo fijo para mantener los pies alineados."""
    resultado = []
    umbral = datos.get("umbral_alfa", UMBRAL_ALFA_POR_DEFECTO)
    if type(umbral) is not int or not 0 <= umbral <= 255:
        raise ValueError("Umbral de transparencia inválido.")

    def guardar(origen):
        cuadro = origen.convert("RGBA")
        cuadro.thumbnail((tamano, tamano), Image.Resampling.LANCZOS)
        if umbral:
            # Tk mezcla el alfa parcial con el fondo de la ventana. Windows
            # solo oculta el color exacto, así que ese borde quedaría oscuro.
            alfa = cuadro.getchannel("A").point(lambda valor: 255 if valor >= umbral else 0)
            cuadro.putalpha(alfa)
        lienzo = Image.new("RGBA", (tamano, tamano))
        lienzo.paste(cuadro, ((tamano - cuadro.width) // 2, tamano - cuadro.height))
        resultado.append(lienzo)

    tipo = datos["tipo"]
    if tipo == "gif":
        with _abrir(_ruta(carpeta, datos["archivo"])) as gif:
            salto = max(1, (gif.n_frames + MAX_CUADROS - 1) // MAX_CUADROS)
            for i in range(0, gif.n_frames, salto):
                gif.seek(i)
                guardar(gif)
    elif tipo == "atlas":
        acciones = datos["acciones"]
        info = acciones.get(accion) or acciones["reposo"]
        columnas, filas, fila = info["columnas"], info["filas"], info["fila"]
        if not 1 <= columnas <= MAX_CUADROS or not 0 <= fila < filas <= 24:
            raise ValueError("Cuadrícula de sprites inválida.")
        archivo = info["archivo"]
        if lado == "izquierda":
            archivo = info.get("archivo_izquierda", archivo)
        with _abrir(_ruta(carpeta, archivo)) as imagen:
            for col in range(columnas):
                caja = (col * imagen.width // columnas, fila * imagen.height // filas,
                        (col + 1) * imagen.width // columnas, (fila + 1) * imagen.height // filas)
                guardar(imagen.crop(caja))
    else:
        acciones = datos["acciones"]
        nombres = acciones.get(accion) or acciones["reposo"]
        for nombre in nombres[:MAX_CUADROS]:
            with _abrir(_ruta(carpeta, nombre)) as imagen:
                guardar(imagen)
    if not resultado:
        raise ValueError("El avatar no tiene cuadros utilizables.")
    return resultado


def importar_avatar(origen, base):
    origen = Path(origen).resolve(strict=True)
    base = Path(base).resolve()
    base.mkdir(parents=True, exist_ok=True)
    nombre = re.sub(r"[^\w -]", "_", origen.stem)[:64] or "Avatar"
    destino = base / nombre
    indice = 2
    while destino.exists():
        destino = base / f"{nombre}_{indice}"
        indice += 1

    with tempfile.TemporaryDirectory(prefix=".avatar-", dir=base) as temporal:
        paquete = Path(temporal) / "paquete"
        paquete.mkdir()
        if origen.is_file() and origen.suffix.lower() == ".gif":
            with _abrir(_ruta(origen.parent, origen.name)) as imagen:
                if imagen.format != "GIF":
                    raise ValueError("El archivo seleccionado no contiene un GIF.")
                imagen.verify()
            shutil.copyfile(origen, paquete / "avatar.gif")
            datos = {"version": 1, "tipo": "gif", "fps": 5, "archivo": "avatar.gif",
                     "umbral_alfa": UMBRAL_ALFA_POR_DEFECTO}
        elif origen.is_dir():
            acciones = {}
            grupos = [("reposo", origen)]
            grupos += [(p.name, p) for p in sorted(origen.iterdir()) if p.is_dir()
                       and not p.is_symlink() and p.name in
                       ("reposo", "caminar", "abrir", "hablar", "codigo", "saludar",
                        "exito", "buscar", "ordenar", "volumen", "molesta", "error",
                        "pensando")]
            for accion, directorio in grupos:
                nombres = []
                for i, imagen in enumerate(sorted(directorio.glob("*.png"))[:MAX_CUADROS]):
                    fuente = _ruta(origen, imagen.relative_to(origen))
                    with _abrir(fuente) as frame:
                        frame.verify()
                    rel = f"{accion}-{i:02}.png"
                    shutil.copyfile(fuente, paquete / rel)
                    nombres.append(rel)
                if nombres:
                    acciones[accion] = nombres
            if not acciones:
                raise ValueError("Selecciona una carpeta con cuadros PNG.")
            acciones.setdefault("reposo", next(iter(acciones.values())))
            datos = {"version": 1, "tipo": "sprites", "fps": 5, "acciones": acciones,
                     "umbral_alfa": UMBRAL_ALFA_POR_DEFECTO}
        else:
            raise ValueError("Selecciona un GIF o una carpeta de sprites PNG.")
        escribir_json(paquete / "avatar.json", datos)
        cargar_cuadros(paquete, datos, "reposo", 64)
        paquete.rename(destino)
    return destino.name
