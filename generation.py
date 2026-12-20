"""Lexical retrieval plus local Gemma inference (Ollama or Transformers)."""
from collections import Counter, defaultdict
from rhyme import rhyme_parts
import json
import math
import os
import re
import urllib.error
import urllib.request

STOP = set("yang dan di ke dari untuk dengan pada ini itu saya anda akan dalam adalah ingin sebuah supaya agar".split())
SYNONYMS = {"persahabatan": {"sahabat", "kawan", "teman"}, "sahabat": {"persahabatan", "kawan"},
            "pendidikan": {"ilmu", "belajar", "guru"}, "alam": {"hutan", "sungai", "bumi", "alam"}}


def tokens(text):
    return [x for x in re.findall(r"\w+", text.casefold()) if len(x) > 1 and x not in STOP]


class Corpus:
    def __init__(self, records):
        self.records = records
        self.docs = [Counter(tokens((" ".join(r.get("themes", [r.get("theme", "")])) + " ") * 3 + " ".join(r["lines"]))) for r in records]
        self.vocabulary = Counter(w for record in records for line in record["lines"] for w in tokens(line))
        self.openings = defaultdict(list)
        for record in records:
            opening = record["lines"][:2]
            for count in (1, 2):
                _, keys = rhyme_parts(opening[:count])
                if len(keys) == count and all(keys):
                    self.openings[tuple(keys)].append(record)
        self.df = Counter(t for doc in self.docs for t in doc)
        self.avg = sum(sum(d.values()) for d in self.docs) / max(len(records), 1)
        self.identities = {" ".join(tokens(" ".join(r["lines"]))) for r in records}

    def search(self, query, limit=4):
        terms = set(tokens(query))
        for term in list(terms):
            terms.update(SYNONYMS.get(term, ()))
        scored = []
        for record, doc in zip(self.records, self.docs):
            length = sum(doc.values())
            score = sum(math.log(1 + (len(self.docs) - self.df[t] + .5) / (self.df[t] + .5)) *
                        (doc[t] * 2.2) / (doc[t] + 1.2 * (.25 + .75 * length / max(self.avg, 1)))
                        for t in terms if doc[t])
            if score > 0:
                scored.append((score, record))
        return [dict(r, score=round(s, 3)) for s, r in sorted(scored, key=lambda x: (-x[0], x[1]["id"]))[:limit]]


FORM_RHYMES = {2: "a-a", 4: "a-b-a-b", 6: "a-b-c-a-b-c", 8: "a-b-c-d-a-b-c-d"}
IDEA_FAMILIES = [
    "kawan sahabat sahabatku teman temanku persahabatan setiakawan",
    "ibu emak mak bonda ibuku ibumu mama ibunda",
    "rindu merindui teringat terkenang merindukan pulang menanti",
    "sedih pilu hiba sunyi sepi air mata menangis duka sayu",
    "ilmu belajar guru cikgu buku mengajar murid",
    "alam hutan bumi sungai laut rimba",
    "kucing kucingku meow bulus mengiau",
    "budi jasa dikenang terima terhutang membalas",
]
GENERAL_WORDS = set("buat cipta karang tulis pantun tema maksud sahaja secara tentang rasa saya aku sangat kerana ketika waktu selepas masih sedang telah sudah tetapi semakin setiap sebagai jangan".split())


def has_topic(lines, request):
    terms = set(tokens(request)) - GENERAL_WORDS
    if not terms:
        return True
    # Keep specific subjects such as "kucing" or "ibu" more important than general feelings.
    anchors = terms - set("sedih gembira rindu sayang suka indah susah jauh dekat baik buruk".split())
    terms = anchors or terms
    for group in ({"kucing", "kucingku"}, {"ibu", "emak", "bonda", "ibuku"}, {"guru", "cikgu"}):
        if group & terms:
            terms = group & terms
            break
    related = set(terms)
    for family in IDEA_FAMILIES:
        words = set(family.split())
        if terms & words:
            related.update(words)
    return bool(related & set(tokens(" ".join(lines))))


# Sensory cues are writing prompts, never ready-made lines.
SCENES = [
    ({"ibu", "emak", "bonda", "ayah", "bapa"}, "Pilih satu kenangan kecil, seperti masakan di dapur, suara di telefon atau tangan yang menyambut di pintu."),
    ({"kucing", "bulus"}, "Bayangkan bekas makanan, tapak kaki atau bunyi loceng di pintu. Ikut peristiwa yang disebut pengguna."),
    ({"sahabat", "kawan", "teman", "persahabatan"}, "Tunjukkan satu tindakan sahabat, seperti berkongsi bekal atau menemani waktu susah."),
    ({"sedih", "pilu", "sunyi", "rindu"}, "Sampaikan perasaan melalui suasana sepi dan satu benda atau kebiasaan yang dirindui."),
    ({"guru", "ilmu", "pelajar"}, "Bayangkan tangan guru membimbing tulisan atau murid yang mula berani mencuba."),
]


def scene_hint(request):
    terms = set(tokens(request))
    return next((hint for words, hint in SCENES if words & terms),
                "Pilih satu benda, tempat atau tindakan khusus yang menghidupkan idea pengguna.")


def meaning_starts(request):
    words = set(tokens(request))
    if words & {"ibu", "emak", "bonda"} and words & {"rindu", "jauh", "merantau", "kampung"}:
        return ["Suara ibu", "Di perantauan aku", "Terbayang senyum ibu", "Ingin kupulang",
                "Bila malam", "Masakan ibu"]
    if words & {"kucing", "kucingku"} and words & {"hilang", "kehilangan"}:
        return ["Kucingku belum", "Di muka pintu", "Mangkuk kecilmu masih", "Kupanggil namamu",
                "Loceng kecilmu", "Masih kunanti"]
    if words & {"persahabatan", "sahabat", "kawan"}:
        return ["Sahabat sejati", "Saat aku tersungkur", "Kau hulurkan tangan", "Bekal sedikit",
                "Kau temani aku", "Jasamu tetap"]
    if words & {"guru", "cikgu"}:
        return ["Tangan guru", "Huruf pertama", "Dulu aku", "Kini berani",
                "Pesan cikgu", "Jasamu tetap"]
    if words & {"alam", "hutan", "sungai"} and words & {"hargai", "jaga", "pelihara", "lindungi", "menjaga"}:
        return ["Sungai jernih", "Di bawah rimbun", "Kita pelihara", "Biar anak",
                "Setiap pokok", "Bumi ini"]
    return []


# Give the model choices that can be paired with a real pembayang in a small collection.
RHYME_HINTS = {
    "i": "hati, diri, menemani, kembali, sepi, sejati, hari, menghargai",
    "an": "tangan, kenangan, hujan, ingatan, impian, harapan, teman, perjalanan",
    "a": "bersama, jiwa, kita, setia, bahagia, luka, suara, rasa",
    "u": "waktu, dahulu, selalu, rindu, ibu, ilmu, bahu, menunggu",
}


def retry_ending_hints(corpus, half, attempt):
    for plan in (("i", "an", "a", "u"), ("a", "i", "u", "an"))[attempt-1:]:
        keys = plan[:half]
        if all(keys[i:i+2] in corpus.openings for i in range(0, half, 2)):
            return [RHYME_HINTS[key] for key in keys]
    return []


def matching_opening(corpus, meaning, draft, request, previous):
    """Find an intact, attributed pembayang for a new model-written maksud."""
    ends, keys = rhyme_parts(meaning)
    if not all(keys) or len(set(keys)) != len(keys):
        return None
    cues = set(tokens(" ".join(draft + [request])))
    candidates = []
    for record in corpus.openings.get(tuple(keys), ()):
        opening = record["lines"][:len(meaning)]
        full = opening + meaning
        identity = " ".join(tokens(" ".join(full)))
        if identity in corpus.identities or identity == " ".join(tokens(previous)):
            continue
        words, _ = rhyme_parts(opening)
        if len(set(words + ends)) != len(full) or wording_problem(opening, corpus):
            continue
        # Prefer a longer shared ending and imagery already present in the draft.
        sound = sum(next((n for n in (4, 3, 2, 1) if a[-n:] == b[-n:]), 0) for a, b in zip(words, ends))
        image_words = set(tokens(" ".join(opening)))
        scenery = image_words & {"padi", "burung", "bunga", "daun", "pohon", "perahu", "perigi", "pagi",
                                 "petang", "embun", "hujan", "sawah", "sungai", "laman", "taman", "bulan", "melur"}
        rhythm = sum(4 <= len(line.split()) <= 6 for line in opening)
        score = sound + 2 * min(2, len(scenery)) + rhythm + min(4, len(cues & image_words))
        candidates.append((score, record))
    return max(candidates, key=lambda item: item[0])[1] if candidates else None


def pair_with_meaning(corpus, candidates, half, request, previous, cues):
    # Prefer consecutive lines from the same passage; only combine adjacent lines in this order.
    best, best_score = None, -1
    starters = {x.casefold() for x in meaning_starts(request)}
    for start in range(len(candidates) - half + 1):
        meaning = candidates[start:start + half]
        if any(line.casefold().strip(" .,;!?") in starters for line in meaning):
            continue
        if wording_problem(meaning, corpus) or not has_topic(meaning, request):
            continue
        ends, keys = rhyme_parts(meaning)
        if len(set(keys)) != half or not all(keys):
            continue
        opening, sources = [], []
        for i in range(0, half, 2):
            segment = meaning[i:i+2]
            source = matching_opening(corpus, segment, cues + opening, request, previous)
            if not source:
                break
            sources.append(source)
            opening.extend(source["lines"][:len(segment)])
        if len(opening) == half:
            poem = opening + meaning
            identity = " ".join(tokens(" ".join(poem)))
            if (checks(poem)["rhyme_hint"] and identity not in corpus.identities
                    and identity != " ".join(tokens(previous))):
                topic_overlap = len(set(tokens(request)) & set(tokens(" ".join(meaning))))
                balance = sum(4 <= len(line.split()) <= 6 for line in meaning)
                score = 2 * topic_overlap + balance
                if score > best_score:
                    best, best_score = (poem, sources), score
    return best


def wording_problem(lines, corpus):
    for line in lines:
        words = re.findall(r"[a-z]+(?:-[a-z]+)*", line.casefold())
        if ":" in line or re.search(r"\b(subjek|json|pembayang|baris [0-9]|cipta pantun)\b", line, re.I):
            return "Tulis rangkap sahaja tanpa label atau arahan."
        if not 3 <= len(words) <= 8 or any(len(w) > 22 for w in words):
            return "Pendekkan baris yang panjang dan lengkapkan baris yang tergantung."
        if words[-1] in words[:-1] or any(a == b for a, b in zip(words, words[1:])):
            return "Kata diulang dalam baris. Tulis ayat yang mengalir secara semula jadi."
    if len(corpus.vocabulary) > 1000:
        content = [w for w in tokens(" ".join(lines)) if len(w) >= 4]
        unfamiliar = [w for w in content if w not in corpus.vocabulary]
        if len(unfamiliar) >= max(3, len(content) * .35):
            return "Gunakan perkataan Melayu yang lazim dan ayat yang mudah difahami."
    return ""


def make_prompt(request, mode, examples, previous="", kerat=4):
    refs = [x["lines"] for x in examples]
    shape = json.dumps({"lines": [f"baris {i}" for i in range(1, kerat + 1)]})
    instructions = (
        scene_hint(request) + " " +
        f"Anda penulis pantun Bahasa Melayu. Cipta SATU rangkap pantun baharu, tepat {kerat} baris. "
        f"Gunakan rima akhir {FORM_RHYMES[kerat]}, kata akhir berlainan dan sekitar 8-12 suku kata setiap baris. "
        f"{kerat//2} baris pertama ialah pembayang dengan imejan alam atau kehidupan. "
        f"{kerat//2} baris terakhir menyampaikan maksud pengguna. "
        "Hubungkan baris pembayang melalui satu adegan yang dapat dilihat. "
        "Dalam maksud, tunjukkan siapa, apa yang berlaku dan satu butiran yang menyentuh perasaan. "
        "Setiap baris perlu sedap disebut dan membawa makna, termasuk kata akhirnya. "
        "Contoh empat kerat di bawah hanya rujukan tema dan bahasa. Ikut bilangan baris yang diminta. "
        "Jangan salin contoh. Jawab hanya objek JSON berbentuk " + shape
    )
    return "\n".join([instructions, "Input pengguna: " + json.dumps({"mod": mode, "idea": request}, ensure_ascii=False),
                      "Rujukan: " + json.dumps(refs, ensure_ascii=False),
                      "Elakkan mengulang: " + json.dumps(previous, ensure_ascii=False)])


def parse_lines(text, kerat=4):
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    try:
        start = text.index("{")
        item, _ = json.JSONDecoder().raw_decode(text[start:])
        lines = item["lines"]
    except (ValueError, KeyError, TypeError):
        lines = [re.sub(r"^\s*(?:\d+[.)]\s*|[-*]\s+)", "", x).strip()
                 for x in text.splitlines() if x.strip() and not x.strip().startswith("```")]
    if not isinstance(lines, list) or len(lines) != kerat or not all(isinstance(x, str) and x.strip() and not any(c in x.strip() for c in "\r\n") and len(x) <= 250 for x in lines):
        raise ValueError(f"Model perlu menghasilkan tepat {kerat} baris. Sila jana semula.")
    return [x.strip() for x in lines]


def checks(lines):
    endings, keys = rhyme_parts(lines)
    half = len(keys) // 2
    rhyme = (len(keys) in FORM_RHYMES and all(keys) and keys[:half] == keys[half:]
             and len(set(keys[:half])) == half and len(set(endings)) == len(endings))
    return {"line_count": len(lines), "rhyme_scheme": FORM_RHYMES[len(lines)], "four_lines": len(lines) == 4, "word_counts": [len(re.findall(r"\w+", x)) for x in lines],
            "end_words": endings, "rhyme_hint": rhyme,
            "review_note": "Petunjuk rima menggunakan ejaan hujung perkataan sahaja. Semak bunyi, suku kata, bahasa dan makna secara manual."}


class Gemma:
    def __init__(self):
        self.backend = os.getenv("MODEL_BACKEND", "ollama")
        self.model = os.getenv("GEMMA_MODEL", "gemma3:4b" if self.backend == "ollama" else "google/gemma-3-1b-it")
        self.adapter = os.getenv("GEMMA_ADAPTER", "").strip()
        self.base = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
        self.pipe = None

    def status(self):
        if self.backend == "ollama":
            try:
                with urllib.request.urlopen(self.base + "/api/tags", timeout=3) as response:
                    models = json.load(response).get("models", [])
                available = any(x.get("name") in (self.model, self.model + ":latest") or x.get("model") == self.model for x in models)
                return {"ready": available, "message": "Gemma sedia." if available else f"Muat turun model dahulu: ollama pull {self.model}"}
            except (OSError, ValueError):
                return {"ready": False, "message": "Ollama belum disambungkan. Pasang dan jalankan Ollama dahulu."}
        if self.backend == "transformers":
            import importlib.util
            required = ("torch", "transformers", "accelerate", "peft", "bitsandbytes") if self.adapter else ("torch", "transformers", "accelerate")
            installed = all(importlib.util.find_spec(x) for x in required)
            return {"ready": self.pipe is not None, "can_load": installed,
                    "message": "Gemma sedia." if self.pipe else "Model dimuatkan pada permintaan pertama; akses Hugging Face dan fail model diperlukan." if installed else "Pasang requirements-transformers.txt dahulu."}
        return {"ready": False, "message": "MODEL_BACKEND mesti ollama atau transformers."}

    def generate(self, prompt, kerat=4, starts=None):
        if self.backend == "ollama":
            shape = {
                "type": "object", "required": ["lines"], "additionalProperties": False,
                "properties": {"lines": {"type": "array", "minItems": kerat, "maxItems": kerat,
                                         "items": {"type": "string"}}},
            }
            if starts:
                fields = {f"baris{i}": {"type": "string", "pattern":
                          "^" + re.escape(start).replace(r"\\ ", " ") + r" [A-Za-z][A-Za-z '-]{2,45}[.,;!?]?$"}
                          for i, start in enumerate(starts, 1)}
                shape = {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}
            payload = {"model": self.model, "messages": [{"role": "user", "content": prompt}],
                       "stream": False, "format": shape, "options": {"temperature": .85, "num_predict": 350, "num_ctx": 4096}}
            req = urllib.request.Request(self.base + "/api/chat", json.dumps(payload).encode(), {"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=180) as response:
                    text = json.load(response)["message"]["content"]
                    if starts:
                        try:
                            item = json.loads(text)
                            return json.dumps({"lines": [item[k] for k in fields]}, ensure_ascii=False)
                        except (ValueError, TypeError, KeyError):
                            pass
                    return text
            except urllib.error.HTTPError as exc:
                raise RuntimeError(f"Ollama menolak permintaan ({exc.code}). Pastikan model {self.model} telah dimuat turun.") from exc
            except OSError as exc:
                raise RuntimeError("Tidak dapat menghubungi Ollama. Pastikan Ollama sedang berjalan.") from exc
        if self.backend != "transformers":
            raise RuntimeError("MODEL_BACKEND tidak dikenali.")
        if self.pipe is None:
            try:
                import torch
                from transformers import AutoModelForImageTextToText, AutoProcessor, BitsAndBytesConfig, pipeline
                dtype = torch.bfloat16 if torch.cuda.is_available() and torch.cuda.is_bf16_supported() else torch.float16 if torch.cuda.is_available() else torch.float32
                if self.adapter:
                    from peft import PeftModel
                    processor = AutoProcessor.from_pretrained(self.model)
                    quantization = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                                                      bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=dtype)
                    base_model = AutoModelForImageTextToText.from_pretrained(
                        self.model, device_map="auto", torch_dtype=dtype,
                        attn_implementation="eager", quantization_config=quantization)
                    model = PeftModel.from_pretrained(base_model, self.adapter)
                    self.pipe = pipeline("image-text-to-text", model=model, processor=processor)
                else:
                    self.pipe = pipeline("text-generation", model=self.model,
                                         device_map="auto", dtype=dtype)
            except Exception as exc:
                raise RuntimeError("Gemma gagal dimuatkan. Semak pemasangan Transformers/PyTorch, akses model Hugging Face, dan memori GPU. Lihat README.") from exc
        if self.adapter:
            conversation = [{"role": "user", "content": [{"type": "text", "text": prompt}]}]
            result = self.pipe(conversation, max_new_tokens=350, do_sample=True, temperature=.85, top_p=.95)
        else:
            result = self.pipe([{"role": "user", "content": prompt}], max_new_tokens=350, do_sample=True, temperature=.85, top_p=.95)
        generated = result[0]["generated_text"]
        return generated[-1]["content"] if isinstance(generated, list) else generated


def generate_pantun(corpus, model, request, mode, previous="", kerat=4, feedback=""):
    examples = corpus.search(request, limit=2)
    prompt = make_prompt(request, mode, examples, "" if feedback else previous, kerat)
    if feedback:
        revision = json.dumps({"draf": previous, "maklum_balas": feedback}, ensure_ascii=False)
        prompt += ("\nSemak semula draf mengikut maklum balas pembaca. Kekalkan tema dan bentuk pantun. " + revision)
    half = kerat // 2
    last_error = ""
    draft = []
    for attempt in range(3):
        sources = []
        try:
            if attempt and corpus.records and not last_error.startswith("Draf mengulang"):
                subject = " ".join(w for w in tokens(request) if w not in GENERAL_WORDS) or request
                instruction = (f"Tulis rangkaian baris maksud yang saling bersambung tentang {json.dumps(request, ensure_ascii=False)}. "
                               f"Sebut subjek ({subject}) dengan jelas. {scene_hint(request)} "
                               "Bayangkan anda sendiri yang mengalaminya. Gunakan bahasa Melayu yang biasa dan lembut. "
                               "Setiap baris 4 hingga 6 perkataan. Pelbagaikan bunyi akhir. "
                               "Contoh gaya untuk tajuk lain: Baju ayah masih kusimpan, bau tembakau belum hilang. "
                               "Jawab JSON lines.")
                if feedback:
                    instruction += "\nSemakan pembaca: " + revision
                endings = retry_ending_hints(corpus, half, attempt)
                if endings:
                    count, starters = half, []
                    instruction += (f"\nTulis tepat {count} baris maksud sahaja. Sebut {subject} pada baris pertama. "
                                    "Pilih satu kata akhir yang sesuai bagi setiap baris. Jangan senaraikan pilihan.")
                    for i, choices in enumerate(endings, 1):
                        instruction += f"\nKata akhir baris {i}: {choices}."
                else:
                    count = half + 2
                    starters = meaning_starts(request)[:count]
                    if starters:
                        instruction += "\nSambung setiap permulaan frasa ini dengan satu gambaran yang tepat: " + json.dumps(starters)
                candidates = parse_lines(model.generate(instruction, count, starts=starters), count)
                paired = pair_with_meaning(corpus, candidates, half, request, previous, draft[:half])
                if not paired:
                    raise ValueError("Belum ditemui rangkap yang serasi dengan idea dan rima. Sila jana semula.")
                lines, sources = paired
            else:
                instruction = prompt
                if attempt:
                    instruction += "\nTulis semula baris lengkap. " + last_error
                lines = parse_lines(model.generate(instruction, kerat), kerat)
            draft = lines
            if not has_topic(lines[half:], request):
                raise ValueError("Maksud belum menyampaikan idea asal. Gunakan butiran khusus daripada idea pengguna.")
            problem = wording_problem(lines, corpus)
            if problem:
                raise ValueError(problem)
            identity = " ".join(tokens(" ".join(lines)))
            if identity in corpus.identities or identity == " ".join(tokens(previous)):
                raise ValueError("Draf mengulang pantun sedia ada. Cipta pantun yang baharu.")
            assessment = checks(lines)
            if not assessment["rhyme_hint"]:
                ends = ", ".join(assessment["end_words"])
                paired = pair_with_meaning(corpus, lines[half:], half, request, previous, lines[:half])
                if paired:
                    lines, sources = paired
                    assessment = checks(lines)
                else:
                    raise ValueError(f"Rima akhir ({ends}) belum sepadan. Sila jana semula.")
            opening_ids = list(dict.fromkeys(r["id"] for r in sources))
            references = list({r["id"]: r for r in [*sources, *examples]}.values())
            note = (f"Pembayang dipetik daripada {len(opening_ids)} rujukan pertama; maksud dijana oleh Gemma." if sources
                    else "Contoh rujukan dipilih melalui padanan perkataan BM25." if examples
                    else "Gemma menjana tanpa contoh rujukan.")
            return {"kerat": kerat, "poem": "\n".join(lines), "model": model.model, "backend": model.backend,
                    "opening_from_reference": bool(sources), "opening_reference_ids": opening_ids, "checks": assessment,
                    "references": [{"id": x["id"], "themes": x.get("themes", []), "sources": x["sources"]} for x in references],
                    "retrieval_note": note}
        except ValueError as exc:
            last_error = str(exc)
    raise ValueError(last_error)
