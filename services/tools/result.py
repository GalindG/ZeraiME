"""Resultado común de herramientas, compatible con handlers de texto existentes."""
from dataclasses import dataclass, field
import json
import re


@dataclass(frozen=True)
class ResultadoHerramienta:
    ok: bool
    texto: str
    estado: str = 'completo'
    artefactos: tuple = field(default_factory=tuple)

    def __str__(self):
        return self.texto

    @classmethod
    def de_legacy(cls, value):
        if isinstance(value, cls):
            return value
        if isinstance(value, dict):
            return cls(bool(value.get('ok')), json.dumps(value, ensure_ascii=False, default=str),
                       value.get('estado', 'completo' if value.get('ok') else 'error'), tuple(value.get('artefactos') or ()))
        text = str(value or '')
        failed = not text.strip() or bool(re.match(r'\s*(ERROR|FALL[ÓO]|TIMEOUT|CANCELADO|NO DISPONIBLE)', text, re.I))
        failed |= bool(re.search(r'^exit\s+(?!0\b)-?\d+', text, re.I))
        return cls(not failed, text, 'timeout' if text.startswith('TIMEOUT') else 'error' if failed else 'completo')
