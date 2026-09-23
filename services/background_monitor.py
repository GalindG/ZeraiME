import threading
import time
import psutil
from model.config_manager import cargar_configuracion
from model.task_manager import obtener_tareas_vencidas, marcar_notificada
from services.ai_agent import generar_reaccion_autonoma

class SystemMonitor:
    def __init__(self, callback_gui):
        self.callback_gui = callback_gui
        self.corriendo = True
        self.bateria_baja_notificada = False
        self.hilo = threading.Thread(target=self._loop, daemon=True)
        self.hilo.start()

    def _loop(self):
        while self.corriendo:
            config = cargar_configuracion()

            try:
                bateria = psutil.sensors_battery()
                if bateria:
                    porcentaje = bateria.percent
                    conectado = bateria.power_plugged
                    if porcentaje <= 10 and not conectado and not self.bateria_baja_notificada:
                        self.bateria_baja_notificada = True

                        msg_bat = config.get("mensaje_bateria", "¡Batería baja, por favor conecta la computadora!")
                        self.callback_gui(f" {msg_bat} ({porcentaje}%)")

                        texto = generar_reaccion_autonoma(f"Ya le avisaste al usuario que la batería está al {porcentaje}%. Escribe SOLO UNA FRASE corta y natural (con tu personalidad) pidiendo que conecte el cargador, pero muestrate preocupada porque TU sistema en el que vives se va a apagar. NUNCA uses formatos raros ni código.")
                        if texto: self.callback_gui(texto)
                    elif conectado:
                        self.bateria_baja_notificada = False
            except Exception:
                pass

            try:
                vencidas = obtener_tareas_vencidas()
                for t in vencidas:
                    marcar_notificada(t["id"])

                    msg_rec = config.get("mensaje_recordatorio", "¡Es hora de tu recordatorio!")
                    self.callback_gui(f" {msg_rec}: {t['descripcion']}")

                    texto = generar_reaccion_autonoma(
                        f"El usuario acaba de recibir este recordatorio en pantalla: "
                        f"'{t['descripcion']}'. El recordatorio es PARA EL USUARIO: "
                        f"recuérdaselo en segunda persona ('tienes que…', 'te toca…', "
                        f"'debiste…'); PROHIBIDO decirlo como si fuera una tarea tuya "
                        f"('tengo que…'). Escribe SOLO UNA FRASE corta preguntándole si ya "
                        f"lo va a hacer o dándole ánimos. NUNCA uses formato JSON ni código.")
                    if texto: self.callback_gui(texto)
            except Exception:
                pass

            time.sleep(20)