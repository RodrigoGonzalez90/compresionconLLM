"""Candado del modelo.

El backend de llama.cpp tiene un solo contexto (caché KV): dos hilos que lo usen a la vez mezclarían los tokens
de mensajes distintos y producirían paquetes o textos corruptos. Como la API codifica (envío) y decodifica
(recepción en segundo plano) en hilos aparte para no frenar el servidor, cada operación completa
(comprimir o decodificar un mensaje) toma este candado.

Los backends de prueba sin atributo `lock` no necesitan candado.
"""
from contextlib import nullcontext


def usar_modelo(backend):
    """Context manager para usar el modelo de forma exclusiva (reentrante)."""
    lock = getattr(backend, "lock", None)
    return lock if lock is not None else nullcontext()
