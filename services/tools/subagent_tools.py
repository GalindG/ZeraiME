"""Tool de delegación a subagentes de solo lectura."""
from __future__ import annotations

import json


def _archivos(valor):
    if isinstance(valor, (list, tuple)):
        return [str(x) for x in valor]
    texto = str(valor or "").strip()
    if not texto:
        return []
    if texto.startswith("["):
        try:
            datos = json.loads(texto)
            if isinstance(datos, list):
                return [str(x) for x in datos]
        except ValueError:
            pass
    return [x.strip() for x in texto.replace(";", ",").split(",") if x.strip()]


def _h_delegar(p):
    rol = p.get("rol") or p.get("role") or "explorador"
    tarea = p.get("tarea") or p.get("objetivo") or p.get("consulta") or ""
    if not str(tarea).strip():
        return "ERROR: falta 'tarea'."
    from services.subagents import ejecutar, delegar_varios
    from services.run_context import actual
    run = actual()
    detener = (lambda: run.cancel_event.is_set()) if run else None
    evento_cb = (run.config.get("_traza_cb") if run else None)
    roles = [r.strip() for r in str(rol).split(",") if r.strip()]
    if len(roles) > 1:
        resultados = delegar_varios(
            [{"rol": r, "tarea": tarea, "archivos": _archivos(p.get("archivos")),
              "max_pasos": p.get("max_pasos") or 12,
              "evento_cb": evento_cb} for r in roles],
            max_concurrency=p.get("max_concurrencia") or 2,
            debe_detenerse=detener)
        partes = []
        for r, res in zip(roles, resultados):
            if res.get("ok"):
                partes.append(f"## {r}\n{res.get('resumen', '')}")
            else:
                partes.append(f"## {r}\nERROR: {res.get('error')}")
        return "\n\n".join(partes)
    resultado = ejecutar(
        roles[0] if roles else "explorador", tarea, _archivos(p.get("archivos")),
        max_pasos=p.get("max_pasos") or 12,
        max_tokens=p.get("max_tokens") or 6000,
        debe_detenerse=detener, evento_cb=evento_cb)
    if not resultado.get("ok"):
        return "ERROR subagente: " + str(resultado.get("error"))
    extra = " (caché)" if resultado.get("cache") else ""
    return f"Subagente {resultado.get('rol')} terminó{extra}:\n\n" + resultado.get("resumen", "")
