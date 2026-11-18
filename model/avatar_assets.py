"""Lectura e importación de avatares con un presupuesto de cuadros y píxeles."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile

from PIL import Image, ImageOps

from utils.atomic_store import escribir_json


MAX_CUADROS = 48
MAX_BYTES = 68 * 1024 * 1024
MAX_LADO = 4096
_MAX_PIXELES_ANTERIOR = 4_000_000
UMBRAL_ALFA_POR_DEFECTO = 128
INCLUIDO = Path(__file__).resolve().parents[1] / "resources" / "avatars" / "Zerai_Mini"
IMAGENES = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
_CAPAS_REPOSO = ("cuerpo.png", "fondo_ojos.png", "pupilas.png")
# Las copias distribuidas antes de 2× podían tener un manifiesto sin «pensando».
_ATLAS_ORIGINALES = {
    "base.png": "4dc02655b6f740b42da7118e65f81637439d28e9c38499f08c11f06bdbc0ea0e",
    "base1.png": "216ea7852f26809e4bcc44ec5eb7aa959422cc3fe2ecfe4e31d0bd55dd71a174",
    "gestos.png": "c75945babed0eeb6ac498f17ca1262ffabd02c9025673ce1fea7dcd0226be323",
    "gestos1.png": "6e4c94376e5c67d1d7bfdaaea43436997519e20883f0086ec0f83d5aade8fa7f",
    "pensando.png": "3a0f573c04909631d2fd21c61595972d010c12cb0236f098aada88edd6303676",
}
_ACCIONES_PREVIAS = {
    "reposo": ("base", 4, 0), "caminar": ("base", 4, 1),
    "abrir": ("base", 4, 2), "hablar": ("base", 4, 3), "codigo": ("base", 4, 3),
    "saludar": ("gestos", 5, 0), "exito": ("gestos", 5, 0),
    "buscar": ("gestos", 5, 1), "ordenar": ("gestos", 5, 2),
    "volumen": ("gestos", 5, 3), "molesta": ("gestos", 5, 4),
    "error": ("gestos", 5, 4), "pensando": ("pensando", 1, 0),
}


def manifest(carpeta):
    path = Path(carpeta) / "avatar.json"
    if not path.is_file():
        return None
    if path.stat().st_size > 64 * 1024:
        raise ValueError("El manifiesto del avatar es demasiado grande.")
    datos = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(datos, dict) or datos.get("version") != 1
            or datos.get("tipo") not in ("atlas", "gif", "sprites", "imagen", "capas")):
        raise ValueError("Formato de avatar desconocido.")
    return datos


def es_copia_anterior(carpeta, datos):
    """Reconoce exclusivamente el paquete de fábrica con o sin el gesto posterior."""
    if datos.get("tipo") != "atlas":
        return False
    acciones = datos.get("acciones") or {}
    esperadas = dict(_ACCIONES_PREVIAS)
    if "pensando" not in acciones:
        esperadas.pop("pensando")
    if not isinstance(acciones, dict) or set(acciones) != set(esperadas):
        return False
    base = {k: v for k, v in datos.items() if k != "acciones"}
    if base != {"version": 1, "tipo": "atlas", "fps": 5, "mirada": True,
                "cuadro_mirada_izquierda": 3, "cuadro_mirada_derecha": 3,
                "umbral_alfa": 128}:
        return False
    archivos = set()
    for nombre, (recurso, filas, fila) in esperadas.items():
        derecho = recurso + ".png"
        izquierdo = derecho if recurso == "pensando" else recurso + "1.png"
        if acciones[nombre] != {"archivo": derecho, "archivo_izquierda": izquierdo,
                                "columnas": 4, "filas": filas, "fila": fila}:
            return False
        archivos.update((derecho, izquierdo))
    try:
        for archivo in archivos:
            with _ruta(carpeta, archivo).open("rb") as fuente:
                if hashlib.file_digest(fuente, "sha256").hexdigest() != _ATLAS_ORIGINALES[archivo]:
                    return False
        return True
    except (OSError, ValueError):
        return False


def datos_avatar(carpeta):
    carpeta = Path(carpeta)
    if not carpeta.is_dir():
        return None
    datos = manifest(carpeta)
    if datos:
        return datos
    if (carpeta / "cuerpo.png").is_file():
        return {"version": 1, "tipo": "capas"}
    imagenes = [p for p in carpeta.iterdir() if p.suffix.lower() in IMAGENES and p.is_file()]
    if len(imagenes) == 1:
        return {"version": 1, "tipo": "imagen", "archivo": imagenes[0].name}
    return None


def _ruta(carpeta, nombre):
    base = Path(carpeta).resolve()
    ruta = (base / nombre).resolve()
    if not ruta.is_relative_to(base) or not ruta.is_file() or ruta.stat().st_size > MAX_BYTES:
        raise ValueError("Archivo de avatar no válido.")
    return ruta


def _abrir(ruta, *, cuadrada=False, atlas=False):
    imagen = Image.open(ruta)
    es_cuadrada = imagen.width == imagen.height
    limite_anterior = not cuadrada and not es_cuadrada and (
        imagen.width * imagen.height <= _MAX_PIXELES_ANTERIOR)
    limite_nuevo = max(imagen.size) <= MAX_LADO and (es_cuadrada or atlas)
    if not (limite_anterior or limite_nuevo):
        imagen.close()
        raise ValueError("Usa una imagen cuadrada de hasta 4096 × 4096 para un avatar individual "
                         "o una hoja con cuadrícula declarada para varios sprites.")
    return imagen


def cargar_cuadros(carpeta, datos, accion, tamano, lado="derecha", *,
                   alfa_suave=False, max_cuadros=MAX_CUADROS):
    """Cada cuadro se compone en un lienzo fijo para mantener los pies alineados."""
    resultado = []
    umbral = datos.get("umbral_alfa", UMBRAL_ALFA_POR_DEFECTO)
    if type(umbral) is not int or not 0 <= umbral <= 255:
        raise ValueError("Umbral de transparencia inválido.")

    def guardar(origen):
        cuadro = origen.convert("RGBA")
        cuadro.thumbnail((tamano, tamano), Image.Resampling.LANCZOS)
        if umbral and not alfa_suave:
            # Tk mezcla el alfa parcial con el fondo de la ventana. Windows
            # solo oculta el color exacto, así que ese borde quedaría oscuro.
            alfa = cuadro.getchannel("A").point(lambda valor: 255 if valor >= umbral else 0)
            cuadro.putalpha(alfa)
        lienzo = Image.new("RGBA", (tamano, tamano))
        lienzo.paste(cuadro, ((tamano - cuadro.width) // 2, tamano - cuadro.height))
        resultado.append(lienzo)

    tipo = datos["tipo"]
    if tipo == "imagen":
        with _abrir(_ruta(carpeta, datos["archivo"]), cuadrada=True) as imagen:
            guardar(ImageOps.exif_transpose(imagen))
    elif tipo == "capas":
        cuerpo, *ojos = _CAPAS_REPOSO
        with _abrir(_ruta(carpeta, cuerpo)) as original:
            imagen = original.convert("RGBA")
        def componer(nombre):
            if not (Path(carpeta) / nombre).is_file():
                return False
            with _abrir(_ruta(carpeta, nombre)) as capa:
                if capa.size != imagen.size:
                    raise ValueError("Las capas del avatar deben usar el mismo lienzo que cuerpo.png.")
                imagen.alpha_composite(capa.convert("RGBA"))
            return True

        for nombre in ojos:
            componer(nombre)
        guardar(imagen)
        if accion == "hablar" and componer("boca_abierta.png"):
            guardar(imagen)
    elif tipo == "gif":
        with _abrir(_ruta(carpeta, datos["archivo"])) as gif:
            salto = max(1, (gif.n_frames + max_cuadros - 1) // max_cuadros)
            for i in range(0, gif.n_frames, salto):
                gif.seek(i)
                guardar(gif)
    elif tipo == "atlas":
        acciones = datos["acciones"]
        info = acciones.get(accion) or acciones["reposo"]
        columnas, filas, fila = info["columnas"], info["filas"], info["fila"]
        archivo = info["archivo"]
        if lado == "izquierda":
            archivo = info.get("archivo_izquierda", archivo)
            fila = info.get("fila_izquierda", fila)
        if not 1 <= columnas <= MAX_CUADROS or not 0 <= fila < filas <= 24:
            raise ValueError("Cuadrícula de sprites inválida.")
        with _abrir(_ruta(carpeta, archivo), atlas=True) as imagen:
            if imagen.width < columnas or imagen.height < filas:
                raise ValueError("La cuadrícula no cabe en la hoja de sprites.")
            salto = max(1, (columnas + max_cuadros - 1) // max_cuadros)
            for col in range(0, columnas, salto):
                caja = (col * imagen.width // columnas, fila * imagen.height // filas,
                        (col + 1) * imagen.width // columnas, (fila + 1) * imagen.height // filas)
                cuadro = imagen.crop(caja)
                if info.get("ajustar_por_alto") and cuadro.width > cuadro.height:
                    # Las filas 4×5 se dibujan a la misma altura que las 4×4.
                    # El atlas conserva una celda más ancha para las poses con brazos abiertos.
                    alto = cuadro.height
                    ventana = (cuadro.width - alto) // 2
                    cuadro = cuadro.crop((ventana, 0, ventana + alto, alto))
                guardar(cuadro)
    else:
        acciones = datos["acciones"]
        nombres = acciones.get(accion) or acciones["reposo"]
        salto = max(1, (min(len(nombres), MAX_CUADROS) + max_cuadros - 1) // max_cuadros)
        for nombre in nombres[:MAX_CUADROS:salto]:
            with _abrir(_ruta(carpeta, nombre)) as imagen:
                guardar(imagen)
    if not resultado:
        raise ValueError("El avatar no tiene cuadros utilizables.")
    return resultado


def _copiar_paquete(origen, destino, datos):
    tipo = datos["tipo"]
    acciones = datos.get("acciones", {})
    if tipo == "capas":
        archivos = [nombre for nombre in (*_CAPAS_REPOSO, "boca_abierta.png")
                    if (origen / nombre).is_file()]
    elif tipo == "atlas":
        archivos = {info.get("archivo_izquierda", info["archivo"]) for info in acciones.values()}
        archivos.update(info["archivo"] for info in acciones.values())
    elif tipo == "sprites":
        archivos = {nombre for cuadros in acciones.values() for nombre in cuadros[:MAX_CUADROS]}
    else:
        archivos = [datos["archivo"]]
    for nombre in archivos:
        fuente = _ruta(origen, nombre)
        copia = destino / fuente.relative_to(origen)
        copia.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(fuente, copia)
    for accion in acciones:
        cargar_cuadros(destino, datos, accion, 64)
        if tipo == "atlas" and ("archivo_izquierda" in acciones[accion] or "fila_izquierda" in acciones[accion]):
            cargar_cuadros(destino, datos, accion, 64, lado="izquierda")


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
        elif origen.is_file() and origen.suffix.lower() in IMAGENES:
            with _abrir(_ruta(origen.parent, origen.name), cuadrada=True) as imagen:
                imagen.verify()
            nombre_archivo = "avatar" + origen.suffix.lower()
            shutil.copyfile(origen, paquete / nombre_archivo)
            datos = {"version": 1, "tipo": "imagen", "archivo": nombre_archivo}
        elif (origen.is_dir() and (datos := datos_avatar(origen))
              and (datos["tipo"] == "capas" or (origen / "avatar.json").is_file())):
            _copiar_paquete(origen, paquete, datos)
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
            raise ValueError("Selecciona una imagen cuadrada, un GIF o una carpeta de sprites PNG.")
        escribir_json(paquete / "avatar.json", datos)
        cargar_cuadros(paquete, datos, "reposo", 64)
        paquete.rename(destino)
    return destino.name
