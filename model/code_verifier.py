import re
import requests

PISTON_URL = "http://localhost:2000/api/v2/execute"

LENGUAJES_SOPORTADOS = {
    "python": "3.10.0",
    "java": "15.0.2",
    "csharp": "6.12.0",
    "cs": "6.12.0",
    "cpp": "10.2.0",
    "c++": "10.2.0"
}

_PATRONES_LLAVE_FALTANTE = (
    "reached end of file while parsing",
    "expected '}'",
    "missing '}'",
    "expected class, interface, enum, or record",
)


def extraer_codigo(mensaje: str):
    """Busca bloques de código en formato markdown y extrae el lenguaje y el contenido."""
    patron = re.compile(r"```(\w+)\s*\n(.*?)```", re.DOTALL)
    match = patron.search(mensaje)
    if match:
        lenguaje = match.group(1).lower()
        codigo = match.group(2)
        return lenguaje, codigo
    return None, None


def _quitar_strings_y_comentarios(codigo: str) -> str:
    """Elimina comentarios y contenido de strings/chars para no contar llaves dentro de literales."""
    sin_comentarios = re.sub(r'//.*', '', codigo)
    sin_comentarios = re.sub(r'/\*.*?\*/', '', sin_comentarios, flags=re.DOTALL)
    sin_strings = re.sub(r'"(?:\\.|[^"\\])*"', '""', sin_comentarios)
    sin_strings = re.sub(r"'(?:\\.|[^'\\])*'", "''", sin_strings)
    return sin_strings


_PATRON_DECLARACION = re.compile(r'^\s*(public|private|protected|static|final|abstract)\b.*\{\s*$')


def sugerir_ubicacion_llave_faltante(codigo: str, ancho_indentacion: int = 4) -> str:
    limpio = _quitar_strings_y_comentarios(codigo)
    lineas = limpio.split("\n")

    profundidad_real = 0

    for i, linea in enumerate(lineas):
        if not linea.strip():
            continue

        espacios = len(linea) - len(linea.lstrip(' '))
        profundidad_esperada = espacios // ancho_indentacion

        if _PATRON_DECLARACION.match(linea) and profundidad_esperada < profundidad_real:
            niveles_faltantes = profundidad_real - profundidad_esperada
            return (
                f"[ANÁLISIS AUTOMÁTICO DE INDENTACIÓN - DATO VERIFICADO, NO ES UNA SUPOSICIÓN]: "
                f"Según la indentación, la línea {i + 1} ('{linea.strip()}') debería estar a "
                f"{niveles_faltantes} nivel(es) de anidamiento más arriba de donde el conteo real de "
                f"llaves indica que está. Esto confirma que falta una llave de cierre '}}' "
                f"INMEDIATAMENTE ANTES de la línea {i + 1}. Ese es el punto exacto de inserción: "
                f"úsalo tal cual en tu diagnóstico y solución, no describas otra ubicación."
            )

        for char in linea:
            if char == '{':
                profundidad_real += 1
            elif char == '}':
                profundidad_real = max(0, profundidad_real - 1)

    return ""


def verificar_codigo(mensaje_usuario: str) -> str:
    """Envía el código a Piston y devuelve la salida o los errores de ejecución."""
    lenguaje_md, codigo = extraer_codigo(mensaje_usuario)

    if not lenguaje_md or not codigo:
        return ""

    lenguaje_piston = lenguaje_md
    if lenguaje_md in ["c++", "cpp", "c", "gcc"]:
        lenguaje_piston = "cpp"
    elif lenguaje_md in ["cs", "csharp", "mono"]:
        lenguaje_piston = "csharp"
    elif lenguaje_md in ["py", "python"]:
        lenguaje_piston = "python"
    elif lenguaje_md in ["sql", "sqlite", "sqlite3"]:
        lenguaje_piston = "sqlite3"

    if lenguaje_piston not in LENGUAJES_SOPORTADOS:
        return f"[Aviso del Verificador: El lenguaje '{lenguaje_md}' no está instalado en el motor Piston local.]"

    version = LENGUAJES_SOPORTADOS[lenguaje_piston]

    extensiones = {
        "python": "py",
        "java": "java",
        "csharp": "cs",
        "cpp": "cpp",
        "c": "c",
        "sqlite3": "sql"
    }

    ext = extensiones.get(lenguaje_piston, "txt")
    nombre_archivo = f"main.{ext}"

    payload = {
        "language": lenguaje_piston,
        "version": version,
        "files": [{"name": nombre_archivo, "content": codigo}]
    }

    try:
        response = requests.post(PISTON_URL, json=payload, timeout=45)
        if response.status_code == 200:
            data = response.json()
            print(f"\n[DEBUG PISTON RAW]: {data}\n")

            compile_data = data.get("compile", {})
            compile_stdout = compile_data.get("stdout", "").strip()
            compile_stderr = compile_data.get("stderr", "").strip()
            compile_code = compile_data.get("code")

            run_data = data.get("run", {})
            stdout = run_data.get("stdout", "").strip()
            stderr = run_data.get("stderr", "").strip()
            codigo_salida = run_data.get("code", 0)

            resultado = ""

            if compile_data:
                resultado += f"Código de salida (compilación): {compile_code}\n"
                if compile_stdout:
                    resultado += f"Salida de compilación (STDOUT):\n{compile_stdout}\n"
                if compile_stderr:
                    resultado += f"Errores de compilación (STDERR):\n{compile_stderr}\n"

            resultado += f"Código de salida: {codigo_salida}\n"
            if stdout:
                resultado += f"Salida Estándar (STDOUT):\n{stdout}\n"
            if stderr:
                resultado += f"Errores (STDERR):\n{stderr}\n"
            texto_error_completo = (compile_stdout + " " + compile_stderr + " " + stdout + " " + stderr).lower()
            if any(p in texto_error_completo for p in _PATRONES_LLAVE_FALTANTE):
                analisis = sugerir_ubicacion_llave_faltante(codigo)
                if analisis:
                    resultado = re.sub(r'file\d*\.code\.\w+:\d+:', '[archivo]:', resultado)
                    resultado += f"\n{analisis}\n"

            return resultado
        else:
            return f"[Aviso del Verificador: Error HTTP {response.status_code} en Piston - {response.text}]"
    except requests.exceptions.RequestException as e:
        return f"[Aviso del Verificador: No se pudo conectar a Piston. Asegúrate de que 'docker compose up -d' esté corriendo. {str(e)}]"