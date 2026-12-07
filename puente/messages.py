"""Texts that reach a person (Telegram and tool answers), in English and Spanish."""
from __future__ import annotations

TEXTS = {
    "ask_title": {"en": "PERMISSION NEEDED", "es": "NECESITO PERMISO"},
    "project": {"en": "Project", "es": "Proyecto"},
    "reason": {"en": "Why I ask", "es": "Por qué te pregunto"},
    "action": {"en": "What it wants to do", "es": "Qué quiere hacer"},
    "yes": {"en": "YES", "es": "SÍ"},
    "no": {"en": "NO", "es": "NO"},
    "stop": {"en": "STOP ALL", "es": "PARA TODO"},
    "answered_yes": {"en": "You said YES", "es": "Dijiste que SÍ"},
    "answered_no": {"en": "You said NO", "es": "Dijiste que NO"},
    "answered_stop": {"en": "STOPPED", "es": "PARADO"},
    "answered_text": {"en": "You answered in writing", "es": "Contestaste por escrito"},
    "timeout": {"en": "No answer in time", "es": "Sin respuesta a tiempo"},
    "question_title": {"en": "QUESTION FROM CLAUDE", "es": "PREGUNTA DE CLAUDE"},
    "reminder": {"en": "REMINDER", "es": "RECORDATORIO"},
    "task_done": {"en": "Task finished", "es": "Encargo terminado"},
    "task_failed": {"en": "Task failed", "es": "El encargo ha fallado"},
    "several": {"en": "Several questions are waiting: use the buttons, or reply quoting the message.",
                "es": "Hay varias preguntas esperando: usa los botones, o responde citando el mensaje."},
}

YES_WORDS = {"yes", "y", "ok", "go", "go ahead", "si", "sí", "vale", "adelante", "dale", "hazlo"}
NO_WORDS = {"no", "n", "nope", "stop", "para", "no lo hagas", "cancela"}


def t(key: str, lang: str) -> str:
    item = TEXTS.get(key, {})
    return item.get(lang) or item.get("en") or key


def yes_or_no(text: str) -> str | None:
    """'yes' or 'no' if the free text is unambiguous, else None."""
    clean = text.lower()
    for a, b in (("á", "a"), ("é", "e"), ("í", "i"), ("ó", "o"), ("ú", "u")):
        clean = clean.replace(a, b)
    for sign in ".,;:!?\"'()¡¿-":
        clean = clean.replace(sign, " ")
    clean = " ".join(clean.split())
    if clean in YES_WORDS:
        return "yes"
    if clean in NO_WORDS:
        return "no"
    return None
