"""Editor de proveedores; las comprobaciones de red nunca bloquean Tk."""
import json
import threading

import customtkinter as ctk

from model.provider_config import listar_perfiles_api, guardar_perfil_api, api_disponible
from services.api_client import ClienteAPIOnline, ErrorAPI


def abrir_config_api(owner):
    state = listar_perfiles_api()
    profiles = state["perfiles"]
    window = ctk.CTkToplevel(owner)
    window.title("Proveedores de IA")
    window.geometry("610x760")
    window.minsize(490, 550)
    window.transient(owner.winfo_toplevel())
    scroll = ctk.CTkScrollableFrame(window)
    scroll.pack(fill="both", expand=True, padx=12, pady=12)
    entries, choices = {}, {}

    def label(text):
        ctk.CTkLabel(scroll, text=text, anchor="w").pack(fill="x", pady=(8, 2))

    label("Perfil (escribe un nombre nuevo para guardar otro proveedor)")
    selector = ctk.CTkComboBox(scroll, values=list(profiles))
    selector.pack(fill="x")
    for key, text in (("base_url", "URL base compatible con OpenAI"),
                      ("api_key", "API key"), ("modelo_chat", "Modelo de chat"),
                      ("modelo_codigo", "Modelo de código"), ("modelo_vision", "Modelo de visión (opcional)"),
                      ("max_tokens", "Salida máxima (tokens)"),
                      ("context_window", "Ventana de contexto (tokens)"), ("timeout", "Timeout de red (segundos)")):
        label(text)
        field = ctk.CTkEntry(scroll, show="*" if key == "api_key" else "")
        field.pack(fill="x")
        entries[key] = field
    for key, text, values in (("tools_nativas", "Llamadas nativas a herramientas", ["auto", "si", "no"]),
                              ("token_param", "Parámetro de salida del proveedor", ["max_tokens", "max_completion_tokens"])):
        label(text)
        choices[key] = ctk.CTkComboBox(scroll, values=values, state="readonly")
        choices[key].pack(fill="x")
    require_key = ctk.CTkSwitch(scroll, text="El servidor requiere API key")
    require_key.pack(anchor="w", pady=(10, 4))
    label("Capacidad de imágenes")
    modos_vision = {"Automática": None, "Activada": True, "Desactivada": False}
    vision = ctk.CTkComboBox(scroll, values=list(modos_vision), state="readonly")
    vision.pack(fill="x")
    label('Parámetros adicionales JSON (p. ej. {"thinking":{"type":"disabled"}})')
    params = ctk.CTkTextbox(scroll, height=65)
    params.pack(fill="x")
    role_choices = {}
    for role, text in (("chat", "Proveedor para chat"), ("codigo", "Proveedor para código"), ("vision", "Proveedor para visión")):
        label(text)
        role_choices[role] = ctk.CTkComboBox(scroll, values=["(este perfil)"] + list(profiles), state="readonly")
        role_choices[role].pack(fill="x")
    from view.agent_settings import abrir_recursos
    ctk.CTkButton(scroll, text="Recursos locales y revisión visual", command=lambda: abrir_recursos(owner)).pack(fill="x", pady=12)
    label("Modos activos")
    for key, text in (("modo_api_chat", "Chat por API"), ("modo_api_codigo", "Código por API"),
                      ("api_para_clima", "API para clima"), ("api_para_reacciones", "API para reacciones"),
                      ("api_para_investigacion", "API para investigación")):
        switch = ctk.CTkSwitch(scroll, text=text)
        switch.configure(command=lambda k=key, sw=switch: owner._on_switch_api(k, sw))
        if owner.config.get(key):
            switch.select()
        switch.pack(anchor="w", pady=3)
    status = ctk.CTkLabel(scroll, text="", wraplength=510, justify="left")
    status.pack(fill="x", pady=10)

    def load(name):
        profile = profiles.get(name, {})
        selector.set(name)
        for key, field in entries.items():
            field.delete(0, "end")
            field.insert(0, str(profile.get(key, "")))
        for key, field in choices.items():
            field.set(profile.get(key, "auto" if key == "tools_nativas" else "max_tokens"))
        (require_key.select if profile.get("requiere_clave", True) else require_key.deselect)()
        vision.set(next(k for k, v in modos_vision.items() if v is profile.get("vision")))
        params.delete("1.0", "end")
        params.insert("1.0", json.dumps(profile.get("parametros") or {}, ensure_ascii=False))
        for role, field in role_choices.items():
            value = state["roles"].get(role, state["activo"])
            field.set("(este perfil)" if value == name else value)

    def values():
        data = {key: field.get().strip() for key, field in entries.items()}
        data.update({key: field.get() for key, field in choices.items()})
        data.update(requiere_clave=bool(require_key.get()), vision=modos_vision[vision.get()],
                    parametros=json.loads(params.get("1.0", "end").strip() or "{}"))
        return data

    def save():
        try:
            name = selector.get().strip()
            roles = {role: name if field.get() == "(este perfil)" else field.get() for role, field in role_choices.items()}
            guardar_perfil_api(name, values(), roles=roles)
            from services.ai_agent import invalidar_cache_llm
            invalidar_cache_llm()
            state.update(listar_perfiles_api())
            profiles.update(state["perfiles"])
            selector.configure(values=list(profiles))
            for field in role_choices.values():
                field.configure(values=["(este perfil)"] + list(profiles))
            status.configure(text="Perfil guardado y aplicado.")
        except (ValueError, OSError, TypeError) as exc:
            status.configure(text=str(exc))

    def test():
        try:
            from model.provider_config import _normalizar
            data = _normalizar(values())
            if not api_disponible(data):
                raise ValueError("Falta API key para este servidor")
        except (ValueError, TypeError) as exc:
            status.configure(text=str(exc)); return
        status.configure(text="Comprobando conexión…")
        test_button.configure(state="disabled")

        def worker():
            try:
                client = ClienteAPIOnline(data["api_key"], data["base_url"], data["modelo_chat"], max_tokens=32, timeout=15)
                try:
                    models = client.listar_modelos()
                    message = "Conexión correcta. Modelos: " + ", ".join(models[:12])
                except ErrorAPI as exc:
                    if exc.status_code not in (404, 405):
                        raise
                    response = client.invoke([{"role": "user", "content": "Responde OK"}])
                    message = "Conexión correcta; listado de modelos no disponible."
                    if not response.content:
                        message += " El modelo no emitió texto con el presupuesto de prueba."
            except Exception as exc:
                message = str(exc)
            def finish():
                if window.winfo_exists():
                    status.configure(text=message)
                    test_button.configure(state="normal")
            try:
                owner.after(0, finish)
            except RuntimeError:
                pass
        threading.Thread(target=worker, daemon=True).start()

    row = ctk.CTkFrame(scroll)
    row.pack(fill="x", pady=8)
    ctk.CTkButton(row, text="Guardar perfil", command=save).pack(side="left", padx=4)
    test_button = ctk.CTkButton(row, text="Probar conexión", command=test)
    test_button.pack(side="left", padx=4)
    ctk.CTkButton(row, text="Cerrar", width=75, command=window.destroy).pack(side="left", padx=4)
    selector.configure(command=load)
    load(state["activo"])
    return window
