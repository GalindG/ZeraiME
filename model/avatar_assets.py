"""Lectura e importación de avatares con un presupuesto de cuadros y píxeles."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile

from PIL import Image, ImageOps

from utils.atomic_store import escribir_json
from utils.paths_utils import ICONO_APP


MAX_CUADROS = 48
MAX_BYTES = 68 * 1024 * 1024
MAX_LADO = 4096
_MAX_PIXELES_ANTERIOR = 4_000_000
UMBRAL_ALFA_POR_DEFECTO = 128
INCLUIDO = Path(__file__).resolve().parents[1] / "resources" / "avatars" / "Zerai_Mini"
IMAGENES = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
_CAPAS_REPOSO = ("cuerpo.png", "fondo_ojos.png", "pupilas.png")
# Firmas de las ediciones incluidas. Un manifiesto o PNG personalizado
# conserva su prioridad, incluso si todavía usa el nombre Zerai_Mini.
_ATLAS_ORIGINALES = {
    "base.png": "4dc02655b6f740b42da7118e65f81637439d28e9c38499f08c11f06bdbc0ea0e",
    "base1.png": "216ea7852f26809e4bcc44ec5eb7aa959422cc3fe2ecfe4e31d0bd55dd71a174",
    "gestos.png": "c75945babed0eeb6ac498f17ca1262ffabd02c9025673ce1fea7dcd0226be323",
    "gestos1.png": "6e4c94376e5c67d1d7bfdaaea43436997519e20883f0086ec0f83d5aade8fa7f",
    "pensando.png": "3a0f573c04909631d2fd21c61595972d010c12cb0236f098aada88edd6303676",
}
_ATLAS_2X = {
    "base.png": "72b538957792c647879252a237bb37f85116fe9cd14bd868d5e50387356d5715",
    "base1.png": "623ab4d5959bdd1ece12be65f3462033520de3f50260063a344a9d9cdbeefe20",
    "expresiones.png": "da762cecf02b1424c28d09f651ac3b926f6366af20c1a295f29358f87e7d5aa1",
    "gestos.png": "f86b6046d48916261b3df51c6805d77f28525b757ffa600390f89a27107d1961",
    "gestos1.png": "e0501a999d07e194331b2b7ffec65632dfb7264a4fc875db0dd25c128fcf0309",
    "pensando.png": "c593ab99633dde9941af1b3628dc47982eaa9933f3e2c94c37c1bd4c9898c60c",
}
_MANIFIESTOS_ANTERIORES = {
    "4f6c2dd6a226b5d9230c45e0786955f6780496b305ff28ae6d024f6f1d8f5245": {
        archivo: firma for archivo, firma in _ATLAS_ORIGINALES.items() if archivo != "pensando.png"
    },
    "5b3f7769c1e20130f7adfe06bf7a4d0ecbde318ddcc4d38c0210f4532dc73566": _ATLAS_ORIGINALES,
    "21c83ebadb0792f2c7ab8ea9af15c2351acb8e6d2118b8e1508dcd31441b074e": _ATLAS_2X,
}


def icono_avatar(carpeta, preferido=None):
    predeterminado = Path(ICONO_APP)
    if carpeta is None:
        return predeterminado
    carpeta = Path(carpeta)
    candidatos = []
    if preferido:
        candidatos.append(Path(preferido))
    candidatos += [carpeta / "icono.ico", INCLUIDO.parent / carpeta.name / "icono.ico"]
    if carpeta.name == "ZeraiMiniVariada":
        candidatos.append(predeterminado.with_name("zeraime-variada.ico"))
    return next((icono for icono in candidatos if icono.is_file()), predeterminado)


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
    """Reconoce las copias de fábrica de Zerai Mini anteriores a los cuadros sueltos."""
    if datos.get("tipo") != "atlas":
        return False
    normalizado = json.dumps(datos, sort_keys=True, separators=(",", ":")).encode()
    archivos = _MANIFIESTOS_ANTERIORES.get(hashlib.sha256(normalizado).hexdigest())
    if not archivos:
        return False
    try:
        for archivo, firma in archivos.items():
            with _ruta(carpeta, archivo).open("rb") as fuente:
                if hashlib.file_digest(fuente, "sha256").hexdigest() != firma:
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


def _nombres_sprites(acciones, accion, lado):
    cuadros = acciones.get(accion) or acciones["reposo"]
    if isinstance(cuadros, dict):
        cuadros = cuadros.get(lado) or cuadros.get("derecha")
    if not isinstance(cuadros, list) or not cuadros:
        raise ValueError("La secuencia de sprites no contiene cuadros.")
    return cuadros[:MAX_CUADROS]


def cargar_cuadros(carpeta, datos, accion, tamano, lado="derecha", *,
                   alfa_suave=False, max_cuadros=MAX_CUADROS):
    """Cada cuadro se compone en un lienzo fijo para mantener los pies alineados."""
    resultado = []
    umbral = datos.get("umbral_alfa", UMBRAL_ALFA_POR_DEFECTO)
    if type(umbral) is not int or not 0 <= umbral <= 255:
        raise ValueError("Umbral de transparencia inválido.")

    def guardar(origen, desplazamiento_x=0):
        cuadro = origen.convert("RGBA")
        cuadro.thumbnail((tamano, tamano), Image.Resampling.LANCZOS)
        if umbral and not alfa_suave:
            # Tk mezcla el alfa parcial con el fondo de la ventana. Windows
            # solo oculta el color exacto, así que ese borde quedaría oscuro.
            alfa = cuadro.getchannel("A").point(lambda valor: 255 if valor >= umbral else 0)
            cuadro.putalpha(alfa)
        lienzo = Image.new("RGBA", (tamano, tamano))
        # El ajuste se mide en píxeles del PNG y escala con el DPI de salida.
        x = (tamano - cuadro.width) // 2 + round(desplazamiento_x * cuadro.width / origen.width)
        lienzo.paste(cuadro, (x, tamano - cuadro.height))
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
        nombres = _nombres_sprites(datos["acciones"], accion, lado)
        desplazamientos = datos.get("desplazamientos_x", {})
        if not isinstance(desplazamientos, dict):
            raise ValueError("Los desplazamientos de los sprites deben agruparse por archivo.")
        salto = max(1, (len(nombres) + max_cuadros - 1) // max_cuadros)
        for nombre in nombres[::salto]:
            with _abrir(_ruta(carpeta, nombre)) as imagen:
                ajuste = desplazamientos.get(nombre, 0)
                if type(ajuste) is not int or abs(ajuste) >= imagen.width:
                    raise ValueError("Desplazamiento de sprite inválido.")
                guardar(imagen, ajuste)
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
        archivos = {
            nombre
            for accion in acciones
            for lado in ("derecha", "izquierda")
            for nombre in _nombres_sprites(acciones, accion, lado)
        }
    else:
        archivos = [datos["archivo"]]
    for nombre in archivos:
        fuente = _ruta(origen, nombre)
        copia = destino / fuente.relative_to(origen)
        copia.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(fuente, copia)
    for accion in acciones:
        cargar_cuadros(destino, datos, accion, 64)
        if (tipo == "atlas" and ("archivo_izquierda" in acciones[accion] or "fila_izquierda" in acciones[accion])
                or tipo == "sprites" and isinstance(acciones[accion], dict) and "izquierda" in acciones[accion]):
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
