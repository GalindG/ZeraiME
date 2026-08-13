import subprocess
import requests
import time

from model.constantes import MODELO_CHAT, MODELO_CODIGO

# Modelos que ZeraiME necesita para funcionar. Antes era una copia literal
# de MODELO_CHAT/MODELO_CODIGO de ai_agent.py que había que mantener
# sincronizada a mano; ahora ambos archivos leen de model/constantes.py,
# así que un cambio de modelo solo se hace en un lugar.
MODELOS_REQUERIDOS = (MODELO_CHAT, MODELO_CODIGO)


def verificar_modelos_descargados(url_base: str = "http://localhost:11434") -> list:
    """Consulta qué modelos tiene Ollama descargados y devuelve la lista de
    los que FALTAN de MODELOS_REQUERIDOS (lista vacía = todo completo).

    Se asume que Ollama ya está activo (llamar después de que
    asegurar_ollama_activo() devuelva True) -- si el servidor no responde,
    devuelve MODELOS_REQUERIDOS completa, ya que no se pudo verificar nada."""
    try:
        resp = requests.get(f"{url_base}/api/tags", timeout=3)
        resp.raise_for_status()
        modelos_instalados = {m["name"] for m in resp.json().get("models", [])}
    except Exception as e:
        print(f"[ERROR] No se pudo consultar los modelos instalados en Ollama: {e}")
        return list(MODELOS_REQUERIDOS)

    faltantes = [m for m in MODELOS_REQUERIDOS if m not in modelos_instalados]
    if faltantes:
        print(f"[SISTEMA] Modelos faltantes en Ollama: {faltantes}")
    else:
        print("[SISTEMA] Todos los modelos requeridos ya están descargados.")
    return faltantes


def asegurar_ollama_activo():
    """
    Verifica si el servidor de Ollama ya está respondiendo en el puerto 11434.
    Si no responde, lo lanza automáticamente en segundo plano de forma silenciosa.

    Devuelve:
        True             -> Ollama está activo y listo.
        "no_instalado"   -> No se encontró el ejecutable 'ollama' (no está
                             instalado o no está en el PATH). CAMBIO: antes
                             devolvía False aquí, igual que cualquier otro
                             fallo -- ahora se distingue este caso porque es
                             el único donde tiene sentido mostrarle al
                             usuario un botón para ir a descargar Ollama, en
                             vez de un error genérico.
        False            -> Ollama está instalado pero no logró levantar
                             (timeout, puerto ocupado por otra cosa, etc.).

    NOTA: este True solo confirma que el SERVIDOR responde -- no que los
    modelos estén descargados. Llama a verificar_modelos_descargados()
    después de recibir True para saber si falta descargar algo.
    """
    url_base = "http://localhost:11434"

    # 1. Comprobación rápida: ¿Ya está activo?
    try:
        resp = requests.get(f"{url_base}/", timeout=1)
        if resp.status_code == 200:
            print("[SISTEMA] Ollama ya se encuentra activo en segundo plano.")
            return True
    except requests.RequestException:
        pass  # No está activo, procedemos a encenderlo

    print("[SISTEMA] Ollama no está activo. Iniciando servidor automáticamente...")

    try:
        # 2. Configuración para Windows: CREATE_NO_WINDOW evita
        # que aparezca la molesta ventana negra de la terminal (CMD).
        CREATE_NO_WINDOW = 0x08000000

        subprocess.Popen(
            ["ollama", "serve"],
            creationflags=CREATE_NO_WINDOW,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )

        # 3. Bucle de espera inteligente: damos unos segundos para que
        # el servidor cargue en memoria antes de dejar pasar a Zerai.
        for intento in range(1, 11):
            try:
                resp = requests.get(f"{url_base}/", timeout=1)
                if resp.status_code == 200:
                    print(f"[SISTEMA] Ollama iniciado con éxito (Intento {intento}/10).")
                    return True
            except requests.RequestException:
                time.sleep(1)  # Espera 1 segundo y vuelve a intentar

        print("[ERROR] El servidor de Ollama tardó demasiado tiempo en responder.")
        return False

    except FileNotFoundError:
        print("[ERROR CRÍTICO] No se encontró el ejecutable 'ollama'. ¿Está agregado al PATH del sistema?")
        return "no_instalado"
    except Exception as e:
        print(f"[ERROR CRÍTICO] Falló el arranque automático de Ollama: {e}")
        return False