"""SelecciÃ³n lÃ©xica y por sÃ­mbolos; no necesita embeddings ni otro modelo."""
from __future__ import annotations

import ast
import json
import re


def _estimar_texto(text):
    return (len(str(text or "").encode("utf-8")) + 2) // 3 + 8


def _estimar_contenido(content):
    if isinstance(content, list):
        total = 8
        for parte in content:
            if not isinstance(parte, dict):
                total += _estimar_texto(parte)
            elif parte.get("type") in ("image_url", "input_image"):
                total += 1024
            else:
                total += _estimar_texto(parte.get("text") or parte)
        return total
    return _estimar_texto(content)


def estimar_tokens(value):
    if isinstance(value, dict) and "content" in value:
        total = _estimar_contenido(value.get("content")) + 8
        for campo in ("tool_calls", "tool_call_id", "reasoning_content"):
            if value.get(campo):
                total += estimar_tokens(value[campo])
        return total
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    return _estimar_texto(text)


def preparar_contexto(messages, num_ctx, salida, *, tools=None, objetivo=""):
    """Mantiene instrucciones y petición; pares assistant/tools son indivisibles."""
    messages = [dict(m) for m in messages]
    if objetivo:
        messages = [m for m in messages if not (m.get('role') == 'system' and str(m.get('content', '')).startswith('Objetivo vigente: '))]
    limit = int(num_ctx) - int(salida) - 128 - estimar_tokens(tools or [])
    first_system = [i for i, m in enumerate(messages) if m.get("role") == "system"][:2]
    users = [i for i, m in enumerate(messages) if m.get("role") == "user"]
    pinned = set(first_system + users[-1:])
    goals = [i for i, m in enumerate(messages) if m.get('role') == 'system' and str(m.get('content', '')).startswith('Objetivo vigente: ')]
    if goals:
        pinned.add(goals[-1])
    chosen = {i: messages[i] for i in pinned}
    used = sum(estimar_tokens(m) for m in chosen.values())
    goal = {"role": "system", "content": "Objetivo vigente: " + objetivo} if objetivo else None
    if goal:
        used += estimar_tokens(goal)
    if used > limit:
        raise ValueError("Las instrucciones y la petición exceden el contexto configurado. Reduce el adjunto o aumenta el contexto en Recursos del agente.")
    groups = []
    for i, message in enumerate(messages):
        if i in pinned:
            continue
        if message.get("role") == "tool" and groups and messages[groups[-1][0]].get("tool_calls"):
            groups[-1].append(i)
        else:
            groups.append([i])
    for group in reversed(groups):
        # Un resultado nativo no puede sobrevivir sin la llamada que lo originó.
        if messages[group[0]].get("role") == "tool" and messages[group[0]].get("tool_call_id"):
            continue
        cost = sum(estimar_tokens(messages[i]) for i in group)
        if used + cost <= limit:
            chosen.update({i: messages[i] for i in group})
            used += cost
    result = [chosen[i] for i in sorted(chosen)]
    if goal:
        result.insert(len(first_system), goal)
    return result


def contexto_archivos(files, read, objetivo="", max_total=8000, max_por_archivo=3000):
    terms = set(re.findall(r"[\w.]{3,}", objetivo.lower()))
    candidates = []
    for name in files:
        text = read(str(name))
        if not text:
            continue
        score = sum(4 if term in str(name).lower() else 1 for term in terms if term in (str(name) + " " + text).lower())
        candidates.append((score, str(name), text))
    parts, remaining = [], max_total
    for _, name, text in sorted(candidates, key=lambda item: -item[0]):
        lines = text.splitlines()
        wanted = set(range(min(12, len(lines))))
        symbols = []
        try:
            tree = ast.parse(text) if name.endswith(".py") else None
        except SyntaxError:
            tree = None
        if tree:
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    symbols.append(f"{node.name}:{node.lineno}-{node.end_lineno}")
                    if any(term in node.name.lower() for term in terms):
                        wanted.update(range(node.lineno - 1, node.end_lineno))
                elif isinstance(node, (ast.Import, ast.ImportFrom)):
                    wanted.update(range(node.lineno - 1, node.end_lineno))
        for i, line in enumerate(lines):
            if re.search(r"\b(function|class|export|import)\b", line) and (not terms or any(term in line.lower() for term in terms)):
                wanted.add(i)
            if any(term in line.lower() for term in terms):
                wanted.update(range(max(0, i - 3), min(len(lines), i + 8)))
        if len(text) <= max_por_archivo:
            wanted = set(range(len(lines)))
        header = f"--- {name} (contenido ACTUAL, líneas numeradas) ---\n"
        if symbols:
            header += "Símbolos: " + ", ".join(symbols)[:500] + "\n"
        budget = min(max_por_archivo, remaining)
        if len(header) + 100 > budget:
            continue
        output = header
        last = -1
        for index in sorted(wanted):
            line = ("[... usa leer por rangos para las líneas omitidas ...]\n" if last >= 0 and index > last + 1 else "") + f"{index + 1:4d}| {lines[index]}\n"
            if len(output) + len(line) + 80 > budget:
                break
            output += line
            last = index
        if last < len(lines) - 1:
            output += "[... contenido omitido; consulta leer(nombre, lineas) ...]\n"
        parts.append(output)
        remaining -= len(output) + 2
    return "\n\n".join(parts)[:max_total]


def mensajes_archivos(text):
    """Recortar archivos por separado; priorizar los primeros, más relevantes."""
    blocks = [block.strip() for block in re.split(r'(?m)(?=^--- .+\(contenido ACTUAL, líneas numeradas\))', text) if block.strip()]
    # El presupuesto recorre desde el final: el archivo más relevante va último.
    return [{'role': 'system', 'content': block} for block in reversed(blocks)]
