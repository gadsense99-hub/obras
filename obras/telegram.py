"""Llamadas mínimas a la API de bots de Telegram (solo librería estándar)."""
from __future__ import annotations

import html
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

LIMITE_MENSAJE = 3900  # Telegram admite 4096 caracteres; dejamos margen


def token() -> str | None:
    t = os.environ.get("TELEGRAM_TOKEN")
    if t:
        return t.strip()
    env = Path(__file__).resolve().parents[1] / ".env"  # solo en local; nunca se sube
    if env.exists():
        for linea in env.read_text(encoding="utf-8").splitlines():
            if linea.startswith("TELEGRAM_TOKEN="):
                return linea.split("=", 1)[1].strip()
    return None


def llamar(metodo: str, espera_http: int = 60, **params) -> dict:
    tk = token()
    if not tk:
        raise RuntimeError("Falta TELEGRAM_TOKEN")
    datos = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None}).encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{tk}/{metodo}", data=datos)
    for intento in range(4):
        try:
            with urllib.request.urlopen(req, timeout=espera_http) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            try:
                cuerpo = json.loads(e.read().decode() or "{}")
            except ValueError:
                cuerpo = {"ok": False, "error_code": e.code, "description": f"HTTP {e.code}"}
            espera = (cuerpo.get("parameters") or {}).get("retry_after")
            if e.code == 429 and espera:  # demasiados mensajes seguidos: esperar lo que pide Telegram
                time.sleep(int(espera) + 1)
                continue
            if e.code >= 500 and intento < 3:  # fallo de Telegram: reintentar
                time.sleep(5 * (intento + 1))
                continue
            return cuerpo
        except Exception:
            if intento == 3:
                raise
            time.sleep(5 * (intento + 1))
    return {"ok": False, "description": "demasiados reintentos"}


def _sin_html(texto: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", texto))


def enviar(chat_id: int, texto: str) -> bool:
    """Manda un mensaje. Devuelve False solo si conviene reintentarlo otro día (red o Telegram caídos).
    Si el chat ya no existe o ha bloqueado el bot, devuelve True: reintentar no serviría de nada."""
    if len(texto) > 4096:
        texto = texto[:4000] + "\n…"
    try:
        r = llamar("sendMessage", chat_id=chat_id, text=texto, parse_mode="HTML",
                   disable_web_page_preview="true")
        if not r.get("ok") and r.get("error_code") == 400 and "parse" in (r.get("description") or "").lower():
            # Formato no aceptado: mandarlo como texto simple para que no se pierda
            r = llamar("sendMessage", chat_id=chat_id, text=_sin_html(texto), disable_web_page_preview="true")
    except Exception as e:
        print(f"  aviso: no se pudo contactar con Telegram ({e})")
        return False
    finally:
        time.sleep(1.1)  # Telegram limita a ~1 mensaje por segundo por chat
    if r.get("ok"):
        return True
    print(f"  aviso: Telegram no aceptó el mensaje a {chat_id}: {r.get('description')}")
    return r.get("error_code") in (400, 403)  # chat inexistente o bot bloqueado: no reintentar


def enviar_bloques(chat_id: int, bloques: list[str], cabecera: str = "") -> bool:
    """Junta bloques de texto en los menos mensajes posibles sin pasar del límite.
    Devuelve True si todo se ha enviado (o no tiene sentido reintentarlo)."""
    todo_bien = True
    actual = cabecera
    for b in bloques:
        if actual and len(actual) + len(b) + 2 > LIMITE_MENSAJE:
            todo_bien = enviar(chat_id, actual) and todo_bien
            actual = ""
        actual = f"{actual}\n\n{b}" if actual else b
    if actual:
        todo_bien = enviar(chat_id, actual) and todo_bien
    return todo_bien
