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
    datos: dict = field(default_factory=dict)

    def __str__(self):
        return self.texto

    @classmethod
    def de_legacy(cls, value):
        if isinstance(value, cls):
            return value
        if isinstance(value, dict):
            state = ('cancelado' if value.get('cancelled') else 'timeout' if value.get('timed_out') else
                     value.get('estado') or ('completo' if value.get('ok') else 'error'))
            ok = bool(value.get('ok')) and state not in ('cancelado', 'timeout', 'error', 'invalido')
            return cls(ok, json.dumps(value, ensure_ascii=False, default=str),
                       state, tuple(value.get('artefactos') or value.get('capturas') or ()), value)
        text = str(value or '')
        failed = not text.strip() or bool(re.match(r'\s*(ERROR|FALL[ÓO]|TIMEOUT|CANCELADO|NO DISPONIBLE)', text, re.I))
        failed |= bool(re.search(r'^exit\s+(?!0\b)-?\d+', text, re.I))
        prefix = text.lstrip().upper()
        return cls(not failed, text, 'cancelado' if prefix.startswith('CANCELADO') else
                   'timeout' if prefix.startswith('TIMEOUT') else 'error' if failed else 'completo',
                   datos=getattr(value, 'datos', {}))
