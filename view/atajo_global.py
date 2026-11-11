"""Atajo de Windows con ciclo de vida propio y entrega en la cola de Tk."""
import ctypes
from ctypes import wintypes
import os
import threading


def interpretar_atajo(texto):
    teclas = [parte.strip().lower() for parte in texto.split("+")]
    mods = {"alt": 1, "ctrl": 2, "mayús": 4, "shift": 4, "win": 8}
    especiales = {"espacio": 0x20, "space": 0x20}
    especiales.update({f"f{n}": 0x6F + n for n in range(1, 13)})
    mascara = 0
    for tecla in teclas[:-1]:
        if tecla not in mods:
            raise ValueError("Usa Ctrl, Alt, Mayús o Win como modificadores.")
        mascara |= mods[tecla]
    tecla = teclas[-1]
    codigo = especiales.get(tecla)
    if codigo is None and len(tecla) == 1 and tecla.isascii() and tecla.isalnum():
        codigo = ord(tecla.upper())
    if not mascara or not codigo:
        raise ValueError("Elige un modificador y una letra, número, espacio o F1–F12.")
    return mascara | 0x4000, codigo


class AtajoGlobal:
    def __init__(self, texto, al_pulsar, al_fallar):
        mods, tecla = interpretar_atajo(texto)
        self._cerrado = threading.Event()
        self._hilo_id = None
        self._hilo = None
        if os.name != "nt":
            return

        def recibir():
            user32 = ctypes.windll.user32
            msg = wintypes.MSG()
            user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)
            self._hilo_id = ctypes.windll.kernel32.GetCurrentThreadId()
            if self._cerrado.is_set():
                return
            if not user32.RegisterHotKey(None, 1, mods, tecla):
                al_fallar()
                return
            try:
                while not self._cerrado.is_set() and user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                    if msg.message == 0x0312 and not self._cerrado.is_set():
                        al_pulsar()
            finally:
                user32.UnregisterHotKey(None, 1)

        self._hilo = threading.Thread(target=recibir, daemon=True, name="ZeraiME atajo")
        self._hilo.start()

    def cerrar(self):
        self._cerrado.set()
        if self._hilo_id is not None:
            ctypes.windll.user32.PostThreadMessageW(self._hilo_id, 0x0012, 0, 0)
        if self._hilo is not None:
            self._hilo.join(timeout=0.25)
