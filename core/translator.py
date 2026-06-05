import json
import os
from typing import Callable

from core.glossary import apply_glossary, restore_glossary

SETTINGS_FILE = os.path.join(os.path.expanduser("~"), ".translator_app", "settings.json")

LANG_NAMES = {
    "ru": "Russian",
    "en": "English",
    "ko": "Korean",
    "tr": "Turkish",
    "af": "Afrikaans",
    "pt": "Portuguese",
}


def load_settings() -> dict:
    if not os.path.exists(SETTINGS_FILE):
        return {"deepseek_key": "", "gemini_key": "", "api": "deepseek"}
    with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_settings(settings: dict):
    os.makedirs(os.path.dirname(SETTINGS_FILE), exist_ok=True)
    with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
        json.dump(settings, f, ensure_ascii=False, indent=2)


def _translate_deepseek(text: str, target_lang: str, api_key: str) -> str:
    from openai import OpenAI
    client = OpenAI(api_key=api_key, base_url="https://api.deepseek.com")
    lang_name = LANG_NAMES.get(target_lang, target_lang)
    response = client.chat.completions.create(
        model="deepseek-chat",
        messages=[
            {
                "role": "system",
                "content": (
                    f"You are a professional translator. Translate the following Chinese text to {lang_name}. "
                    "Preserve the original formatting, line breaks, and structure. "
                    "Do NOT translate placeholder tokens that look like __GLOSS_N__ — keep them exactly as is. "
                    "Output only the translated text, nothing else."
                ),
            },
            {"role": "user", "content": text},
        ],
        temperature=0.3,
    )
    return response.choices[0].message.content.strip()


def _translate_gemini(text: str, target_lang: str, api_key: str) -> str:
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=api_key)
    lang_name = LANG_NAMES.get(target_lang, target_lang)
    prompt = (
        f"Translate the following Chinese text to {lang_name}. "
        "Preserve the original formatting, line breaks, and structure. "
        "Do NOT translate placeholder tokens that look like __GLOSS_N__ — keep them exactly as is. "
        "Output only the translated text, nothing else.\n\n"
        f"{text}"
    )
    response = client.models.generate_content(
        model="gemini-2.0-flash",
        contents=prompt,
    )
    return response.text.strip()


def translate_one(text: str, target_lang: str, api: str) -> str:
    """Translate a single text string. Raises ValueError if API key missing."""
    import re
    settings = load_settings()
    api_key = settings.get("deepseek_key" if api == "deepseek" else "gemini_key", "")
    if not api_key:
        raise ValueError(f"請先在設定頁面填入 {'DeepSeek' if api == 'deepseek' else 'Gemini'} API Key")

    stripped = text.strip()
    if not stripped:
        return text

    processed, placeholder_map = apply_glossary(stripped, target_lang)
    if re.fullmatch(r"(__GLOSS_\d+__\s*)+", processed.strip()):
        translated = processed
    else:
        if api == "deepseek":
            translated = _translate_deepseek(processed, target_lang, api_key)
        else:
            translated = _translate_gemini(processed, target_lang, api_key)
    return restore_glossary(translated, placeholder_map)


def translate_segments(
    segments: list[str],
    target_lang: str,
    api: str,
    progress_callback: Callable[[int, int], None] | None = None,
) -> list[str]:
    """
    Translate a list of text segments.
    Returns list of translated strings (same length as input).
    Skips empty segments.
    """
    settings = load_settings()
    api_key = settings.get("deepseek_key" if api == "deepseek" else "gemini_key", "")
    if not api_key:
        raise ValueError(f"請先在設定頁面填入 {'DeepSeek' if api == 'deepseek' else 'Gemini'} API Key")

    results = []
    total = len(segments)

    for i, seg in enumerate(segments):
        if progress_callback:
            progress_callback(i, total)

        stripped = seg.strip()
        if not stripped:
            results.append(seg)
            continue

        # Apply glossary (replace known terms with placeholders)
        processed, placeholder_map = apply_glossary(stripped, target_lang)

        # If entire text is now placeholders, skip API call
        import re
        if re.fullmatch(r"(__GLOSS_\d+__\s*)+", processed.strip()):
            translated = processed
        else:
            if api == "deepseek":
                translated = _translate_deepseek(processed, target_lang, api_key)
            else:
                translated = _translate_gemini(processed, target_lang, api_key)

        # Restore glossary placeholders
        final = restore_glossary(translated, placeholder_map)
        results.append(final)

    if progress_callback:
        progress_callback(total, total)

    return results
