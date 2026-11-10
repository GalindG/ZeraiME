"""Presupuestos locales y revisión visual configurables desde la app."""
import customtkinter as ctk
from model.runtime_settings import obtener_ajustes
from model.config_manager import guardar_configuracion


def abrir_recursos(owner):
    window = ctk.CTkToplevel(owner)
    window.title('Recursos del agente')
    window.geometry('510x620')
    window.transient(owner.winfo_toplevel())
    scroll = ctk.CTkScrollableFrame(window)
    scroll.pack(fill='both', expand=True, padx=12, pady=12)
    values = obtener_ajustes(owner.config)
    entries, switches = {}, {}
    for key, label in (('ollama_url', 'Servidor Ollama'), ('chat_ctx', 'Contexto de chat'),
                       ('codigo_ctx', 'Contexto de código'), ('codigo_salida', 'Tokens por cambio de código'),
                       ('lote_local', 'Lote local (menor usa menos RAM)'),
                       ('cache_prompts_mb', 'Caché adicional del motor (MB; 0 ahorra RAM)'),
                       ('pasos_local', 'Pasos por tarea local'), ('pasos_api', 'Pasos por tarea API')):
        ctk.CTkLabel(scroll, text=label, anchor='w').pack(fill='x', pady=(8, 2))
        entry = ctk.CTkEntry(scroll)
        entry.insert(0, str(values[key])); entry.pack(fill='x')
        entries[key] = entry
    for key, label in (('solo_cpu', 'Usar solo CPU'), ('clasificar_intencion', 'Resolver peticiones ambiguas con el modelo de chat'),
                       ('acciones_estructuradas', 'Guiar las acciones del modelo de código con JSON'),
                       ('revision_visual', 'Pedir aprobación visual al terminar'), ('vision_local', 'Permitir análisis con modelo de visión local')):
        switch = ctk.CTkSwitch(scroll, text=label)
        if values[key]: switch.select()
        switch.pack(anchor='w', pady=(10, 0)); switches[key] = switch
    status = ctk.CTkLabel(scroll, text='', wraplength=440)
    status.pack(fill='x', pady=8)

    def save():
        try:
            from urllib.parse import urlsplit
            data = {key: field.get().strip() for key, field in entries.items()}
            if urlsplit(data['ollama_url']).scheme not in ('http', 'https'):
                raise ValueError('Indica una URL http(s) para Ollama')
            for key in ('chat_ctx', 'codigo_ctx', 'codigo_salida', 'pasos_local', 'pasos_api', 'lote_local', 'cache_prompts_mb'):
                data[key] = int(data[key])
            if not (2048 <= data['chat_ctx'] <= 65536 and 2048 <= data['codigo_ctx'] <= 65536
                    and 256 <= data['codigo_salida'] <= data['codigo_ctx'] // 2
                    and 1 <= data['pasos_local'] <= 500 and 1 <= data['pasos_api'] <= 500
                    and 32 <= data['lote_local'] <= 1024 and 0 <= data['cache_prompts_mb'] <= 4096):
                raise ValueError('Contexto 2048–65536, salida 256–mitad del contexto, pasos 1–500')
            data.update({key: bool(field.get()) for key, field in switches.items()})
            owner.config['agente'] = data
            guardar_configuracion(owner.config)
            from services.ai_agent import invalidar_cache_llm
            invalidar_cache_llm()
            status.configure(text='Recursos guardados. Contexto y pasos: próximo turno. Caché del motor: al iniciar un servidor nuevo.')
        except (ValueError, OSError) as exc:
            status.configure(text=str(exc))
    ctk.CTkButton(scroll, text='Guardar recursos', command=save).pack(pady=8)
    return window
