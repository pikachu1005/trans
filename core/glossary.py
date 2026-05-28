import json
import os
import re

DATA_DIR = os.path.join(os.path.expanduser("~"), ".translator_app")
GLOSSARY_FILE = os.path.join(DATA_DIR, "glossary.json")


def _ensure_data_dir():
    os.makedirs(DATA_DIR, exist_ok=True)


def load_glossary() -> dict:
    """Return glossary dict: { lang_code: { source_text: translated_text } }"""
    _ensure_data_dir()
    if not os.path.exists(GLOSSARY_FILE):
        return {"ru": {}, "en": {}}
    with open(GLOSSARY_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)
    if "ru" not in data:
        data["ru"] = {}
    if "en" not in data:
        data["en"] = {}
    return data


def save_glossary(glossary: dict):
    _ensure_data_dir()
    with open(GLOSSARY_FILE, "w", encoding="utf-8") as f:
        json.dump(glossary, f, ensure_ascii=False, indent=2)


def add_entry(lang: str, source: str, translation: str):
    glossary = load_glossary()
    if lang not in glossary:
        glossary[lang] = {}
    glossary[lang][source] = translation
    save_glossary(glossary)


def delete_entry(lang: str, source: str):
    glossary = load_glossary()
    if lang in glossary and source in glossary[lang]:
        del glossary[lang][source]
        save_glossary(glossary)


def apply_glossary(text: str, lang: str) -> tuple[str, dict]:
    """
    Replace glossary terms in text with placeholders before API call.
    Returns (processed_text, placeholder_map).
    placeholder_map: { placeholder: translation }
    """
    glossary = load_glossary()
    entries = glossary.get(lang, {})
    placeholder_map = {}
    counter = [0]

    def replacer(source, translation):
        key = f"__GLOSS_{counter[0]}__"
        counter[0] += 1
        placeholder_map[key] = translation
        return key

    result = text
    for source in sorted(entries.keys(), key=len, reverse=True):
        translation = entries[source]
        if source in result:
            placeholder = replacer(source, translation)
            result = result.replace(source, placeholder)

    return result, placeholder_map


def restore_glossary(translated_text: str, placeholder_map: dict) -> str:
    """Replace placeholders back with their glossary translations."""
    result = translated_text
    for placeholder, translation in placeholder_map.items():
        result = result.replace(placeholder, translation)
    return result
