"""Categorías de tools para reducir definiciones por turno.

No cambia handlers ni permisos: solo decide qué esquemas/descripciones ve el
modelo. El núcleo siempre está disponible; el resto se activa por intención o
con la tool ``cargar_categoria``.
"""
from __future__ import annotations

NUCLEO = frozenset({
    "leer", "buscar", "ejecutar", "plan", "plan_marcar", "actualizar_plan", "plan_leer",
    "notas_leer", "notas_guardar", "leer_cache", "buscar_web", "leer_web",
    "cargar_categoria",
})

CATEGORIAS = {
    "archivos": {
        "crear", "editar", "aplicar_patch", "agregar", "mover", "mkdir", "eliminar",
        "listar", "localizar", "simbolos", "buscar_archivos",
        "archivos_duplicados", "archivos_renombrar", "archivos_zip",
        "archivos_unzip", "archivo_hash", "uso_disco", "organizar_archivos",
    },
    "codigo": {
        "aplicar_patch", "verificar", "ejecutar_python", "procesos_agente", "entorno",
        "lsp_diagnosticos", "lsp_definicion", "lsp_referencias", "lsp_instalar",
        "lsp_hover", "lsp_code_actions", "lsp_formatear", "delegar",
        "instalar", "descargar", "probar", "sql_ejecutar", "capturar_pagina",
        "capturar_pantalla", "ui_web", "ui_escritorio", "preguntar_usuario",
    },
    "web": {
        "buscar_web", "leer_web", "buscar_imagenes", "http_request",
        "descargar_media", "investigar", "buscar_archivo",
    },
    "documentos": {
        "excel", "convertir_archivo", "convertir_lote", "pdf_operar",
        "documento_crear", "documento_editar", "documento_leer",
        "pdf_latex_crear", "pdf_latex_editar", "latex_estado",
        "office_estado", "office_editar", "office_pdf", "investigar", "capturar_pagina", "abrir",
    },
    "sistema": {
        "procesos", "info_sistema", "finalizar_proceso", "volumen",
        "abrir_carpeta", "abrir_programa", "buscar_programa",
        "registrar_programa", "abrir", "red", "diagnosticar",
        "control_sistema",
    },
    "mcp": {
        "mcp_buscar", "mcp_instalar", "mcp_listar", "mcp_estado",
        "mcp_desinstalar", "mcp_actualizar", "preguntar_usuario",
    },
    "memoria": {
        "memoria_leer", "memoria_guardar", "tarea_crear", "tarea_listar",
        "hora", "clima", "recordatorio", "plan", "plan_marcar",
        "plan_eliminar", "plan_leer", "notas_guardar", "notas_leer",
    },
}

ALIAS_CATEGORIA = {
    "código": "codigo", "codigo": "codigo", "code": "codigo",
    "documento": "documentos", "documentos": "documentos", "docs": "documentos",
    "pdf": "documentos", "office": "documentos",
    "sistema": "sistema", "equipo": "sistema", "programas": "sistema",
    "web": "web", "internet": "web", "investigacion": "web",
    "archivo": "archivos", "archivos": "archivos", "files": "archivos",
    "memoria": "memoria", "plan": "memoria", "notas": "memoria",
    "nucleo": "nucleo", "núcleo": "nucleo", "core": "nucleo",
}


def normalizar_categoria(nombre):
    clave = str(nombre or "").strip().lower()
    return ALIAS_CATEGORIA.get(clave, clave if clave in CATEGORIAS else "")


def nombres_para(categorias=None):
    activas = set(NUCLEO)
    for categoria in categorias or ():
        nombre = normalizar_categoria(categoria)
        if nombre in CATEGORIAS:
            activas |= CATEGORIAS[nombre]
    return activas


def categorias_para_objetivo(objetivo, es_tecnico=False):
    """Heurística de intención; el modelo puede ampliar con cargar_categoria."""
    texto = str(objetivo or "").lower()
    elegidas = set()
    if es_tecnico or any(p in texto for p in (
            "código", "codigo", "programa", "script", "api", "app", "aplicación", "aplicacion",
            "html", "css", "javascript", "python", "compila", "test",
            "error", "módulo", "modulo", "función", "funcion")):
        elegidas.add("codigo")
        elegidas.add("archivos")
        elegidas.add("sistema")
    if any(p in texto for p in (
            "pdf", "documento", "word", "excel", "powerpoint", "pptx",
            "docx", "xlsx", "informe", "investigación", "investigacion",
            "bibliografía", "bibliografia", "tesis", "ensayo", "apa")):
        elegidas.add("documentos")
    if any(p in texto for p in (
            "busca", "buscar", "investiga", "web", "internet", "url",
            "página", "pagina", "http", "noticias", "fuente")):
        elegidas.add("web")
    if any(p in texto for p in (
            "abre", "programa", "proceso", "red", "bluetooth", "volumen",
            "sistema", "escritorio", "carpeta", "diagnóstico", "diagnostico")):
        elegidas.add("sistema")
    if any(p in texto for p in (
            "plan", "nota", "recuerda", "memoria", "recordatorio", "tarea")):
        elegidas.add("memoria")
    if "mcp" in texto:
        elegidas.add("mcp")
    else:
        try:
            from services.mcp import catalog as _mcp_catalog
            for _entry in _mcp_catalog.listar():
                _nombre = " ".join(str(_entry.get(k) or "") for k in
                                   ("titulo", "server_name")).lower()
                if any(t in texto for t in _nombre.split() if len(t) > 3):
                    elegidas.add("mcp")
                    break
        except Exception:
            pass
    return elegidas


def todas_las_categorias():
    return sorted(CATEGORIAS)
