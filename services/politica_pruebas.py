"""La ejecución automática y la creación de nuevas pruebas son decisiones distintas."""

import re

from services.chat_rapido import normalizar


def solicitaron_pruebas(texto):
    frase = normalizar(texto)
    if re.search(
        r"\b(?:sin|omite|evita|no (?:hagas|generes|crees|escribas|quiero|incluyas)) (?:los |las |nuevas? )?(?:tests?|pruebas?|testing)\b",
        frase,
    ):
        return False
    return bool(re.search(r"\b(?:tests?|pruebas|testing|unittest|pytest)\b", frase))


def archivo_pruebas(nombre):
    nombre = str(nombre).lower().replace("\\", "/")
    return bool(
        re.search(
            r"(?:^|/)(?:__tests__|tests?)/|(?:^|/)(?:test_|pruebas?_|ui_check\b|test\.)|(?:_test|\.spec|\.test)\.\w+$",
            nombre,
        )
    )


def indicacion(texto):
    if solicitaron_pruebas(texto):
        return "Escribe las pruebas solicitadas y ejecútalas. Conserva las existentes y corrige la causa de cada fallo."
    return (
        "La aplicación comprueba el código automáticamente. No generes archivos de pruebas, "
        "scripts auxiliares de verificación ni suites dentro del código. Usa los diagnósticos disponibles "
        "para corregir únicamente el programa. No inventes pruebas superadas."
    )
