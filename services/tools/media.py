"""Descarga de audio/vídeo con yt-dlp dentro del proyecto."""
from pathlib import Path


def descargar_media(url, destino=".", solo_audio=False, calidad="best"):
    from services.tools.avanzado import exigir
    exigir()
    from services.tools.archivos_util import resolver_salida
    import yt_dlp
    carpeta = resolver_salida(destino)
    carpeta.mkdir(parents=True, exist_ok=True)
    opciones = {
        "outtmpl": str(carpeta / "%(title).120s.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "restrictfilenames": True,
    }
    if solo_audio:
        opciones["format"] = "bestaudio/best"
        opciones["postprocessors"] = [{
            "key": "FFmpegExtractAudio", "preferredcodec": "mp3",
            "preferredquality": "192"}]
    else:
        opciones["format"] = calidad
    with yt_dlp.YoutubeDL(opciones) as ydl:
        info = ydl.extract_info(url, download=True)
        archivo = ydl.prepare_filename(info)
        if solo_audio:
            archivo = str(Path(archivo).with_suffix(".mp3"))
    return archivo


def _h_descargar_media(p):
    try:
        archivo = descargar_media(
            p.get("url"), p.get("destino") or p.get("carpeta") or ".",
            bool(p.get("solo_audio") or p.get("audio")),
            p.get("calidad") or "best")
        return f"OK descargado: {archivo}"
    except Exception as exc:
        return f"ERROR descarga multimedia: {exc}"
