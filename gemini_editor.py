"""Optional cloud editor for a user-selected local draft."""
import json
import os
import re
from urllib import error, request

from gemini_key import active_key
from generation import FORM_RHYMES, checks, parse_lines, tokens
from rhyme import rhyme_parts


def refine(idea, draft, kerat, feedback, preserve_opening, corpus):
    key = active_key()
    if not key:
        raise RuntimeError("Buka Tukar-Kunci-Gemini.cmd atau tetapkan BINA_PANTUN_GEMINI_API_KEY untuk menggunakan Gemini.")
    model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
    if not re.fullmatch(r"[A-Za-z0-9._-]+", model):
        raise RuntimeError("Semak nama GEMINI_MODEL dalam fail .env.")
    instructions = (
        f"Anda penyunting pantun Melayu. Perhalus satu rangkap {kerat} kerat, rima {FORM_RHYMES[kerat]}. "
        "Utamakan maksud pengguna dan bahasa Melayu Malaysia yang lancar. Hidupkan satu imej atau perbuatan khusus. "
        "Separuh awal pembayang, separuh akhir maksud. Guna kata hujung berlainan, sekitar 8 hingga 12 suku kata sebaris. "
        "Bina satu adegan konkrit yang berkait dengan pengalaman pembaca. Pilih perkataan harian yang tepat. "
        "Gunakan 4 hingga 6 perkataan sebaris jika sesuai. Setiap dua baris perlu lancar apabila dibaca bersama. "
        "Sebelum menjawab, fikirkan beberapa pilihan kata akhir. Buang kata pengisi, ungkapan janggal, "
        "perumpamaan bercampur dan kata yang sekadar ditampal demi rima. Tulis semula seluruh ayat jika perlu. "
        "Ikut maklum balas pembaca. Jangan tambah huraian atau nombor baris. "
        "Berikan dua cadangan lengkap dengan imejan berbeza, terbaik dahulu, dalam senarai JSON cadangan. "
        "Setiap cadangan mengandungi senarai lines."
    )
    if preserve_opening:
        instructions += (" Salin separuh awal draf tepat seperti diberi kerana pembayang itu dipetik daripada sumber. "
                         "Padankan setiap baris maksud dengan bunyi akhir baris pembayang yang sepadan. "
                         "Pilih bunyi vokal akhir dan konsonan akhir yang sepadan.")
        _, endings = rhyme_parts(draft.splitlines()[:kerat//2])
        if len(endings) == kerat//2 and all(endings):
            instructions += " Bunyi akhir setiap baris maksud mengikut turutan: " + ", ".join("-" + k for k in endings) + "."
    verse_schema = {
        "type": "OBJECT",
        "properties": {"lines": {"type": "ARRAY", "items": {"type": "STRING"},
                                 "minItems": kerat, "maxItems": kerat}},
        "required": ["lines"],
    }
    payload = {
        "systemInstruction": {"parts": [{"text": instructions}]},
        "contents": [{"role": "user", "parts": [{"text": json.dumps(
            {"idea": idea, "draf": draft, "maklum_balas": feedback}, ensure_ascii=False)}]}],
        "generationConfig": {"responseMimeType": "application/json", "responseSchema": {
            "type": "OBJECT",
            "properties": {"cadangan": {"type": "ARRAY", "items": verse_schema, "minItems": 2, "maxItems": 2}},
            "required": ["cadangan"]}},
    }
    req = request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                          data=json.dumps(payload).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": key})
    try:
        with request.urlopen(req, timeout=60) as response:
            data = json.load(response)
    except error.HTTPError as exc:
        messages = {400: "Semak kunci API dan tetapan model Gemini.", 403: "Kunci API belum mendapat akses Gemini.",
                    404: "Model Gemini tidak tersedia. Semak GEMINI_MODEL.", 429: "Kuota Gemini telah dicapai. Cuba sebentar lagi."}
        raise RuntimeError(messages.get(exc.code, f"Gemini tidak dapat memproses permintaan ({exc.code}). Cuba lagi sebentar nanti.")) from exc
    except (OSError, ValueError) as exc:
        raise RuntimeError("Gemini tidak dapat dihubungi. Semak sambungan dan cuba lagi.") from exc
    try:
        candidate = data["candidates"][0]
        if candidate.get("finishReason") != "STOP":
            raise ValueError()
        text = "".join(p["text"] for p in candidate["content"]["parts"] if "text" in p and not p.get("thought"))
        options = json.loads(text)["cadangan"]
        if not isinstance(options, list) or not options:
            raise ValueError()
    except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
        raise ValueError("Gemini belum memberikan rangkap lengkap. Draf semasa masih tersedia.") from exc
    reason = "Tiada cadangan lengkap."
    for option in options:
        try:
            lines = parse_lines(json.dumps(option, ensure_ascii=False), kerat)
            return validate_revision(lines, draft, kerat, preserve_opening, corpus, model)
        except ValueError as exc:
            reason = str(exc)
    raise ValueError(reason)


def validate_revision(lines, draft, kerat, preserve_opening, corpus, model):
    assessment = checks(lines)
    if not assessment["rhyme_hint"]:
        raise ValueError("Cadangan Gemini belum memenuhi pola rima. Cuba lagi dengan maklum balas yang lebih khusus.")
    if preserve_opening and lines[:kerat//2] != draft.splitlines()[:kerat//2]:
        raise ValueError("Gemini mengubah pembayang bersumber. Cadangan ini tidak digunakan.")
    poem = "\n".join(lines)
    if poem.strip() == draft.strip():
        raise ValueError("Gemini mengembalikan draf yang sama. Nyatakan perubahan yang anda inginkan.")
    if " ".join(tokens(poem)) in corpus.identities:
        raise ValueError("Cadangan sepadan dengan pantun dalam dataset. Sila cuba lagi.")
    return {"poem": poem, "checks": assessment, "editor_model": model}
