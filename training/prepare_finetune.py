"""Create deterministic Gemma instruction-tuning files from reviewed pantun JSON."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rhyme import rhyme_parts, has_abab


SYSTEM_MESSAGE = (
    "You write original Malay pantun empat kerat in standard Bahasa Melayu. "
    "Use two distinct ABAB rhymes, pairing lines 1/3 and 2/4 with different end words. Return exactly four lines. Use the theme as guidance and preserve its meaning. "
    "Do not copy a complete training example. Return only a JSON object with a "
    '"lines" array containing four strings.'
)


def normalized_poem(lines):
    return " ".join(re.findall(r"\w+", " ".join(lines).casefold()))


def build_examples(records):
    examples = []
    seen = set()
    skipped_rhyme = 0
    skipped_no_theme = 0
    skipped_invalid = 0

    for record in records:
        lines = record.get("lines")
        themes = [str(theme).strip() for theme in record.get("themes", []) if str(theme).strip()]
        if not themes:
            skipped_no_theme += 1
            continue
        if not isinstance(lines, list) or len(lines) != 4 or not all(
            isinstance(line, str) and line.strip() and "\n" not in line and "\r" not in line
            for line in lines
        ):
            skipped_invalid += 1
            continue

        if not has_abab(*rhyme_parts(lines)):
            skipped_rhyme += 1
            continue
        identity = normalized_poem(lines)
        if not identity or identity in seen:
            skipped_invalid += 1
            continue
        seen.add(identity)
        theme = ", ".join(themes)
        answer = json.dumps({"lines": [line.strip() for line in lines]}, ensure_ascii=False)
        example = {
            "id": str(record.get("id") or hashlib.sha256(identity.encode()).hexdigest()[:16]),
            "messages": [
                {"role": "system", "content": SYSTEM_MESSAGE},
                {"role": "user", "content": f"Cipta pantun empat kerat dengan rima a-b-a-b untuk tema ini: {theme}"},
                {"role": "assistant", "content": answer},
            ],
        }
        examples.append(example)

    return examples, {"skipped_rhyme": skipped_rhyme, "skipped_no_theme": skipped_no_theme, "skipped_invalid_or_duplicate": skipped_invalid}


def split_examples(examples, validation_percent):
    validation = []
    training = []
    threshold = validation_percent * 100
    for example in examples:
        digest = hashlib.sha256(example["id"].encode()).hexdigest()
        if int(digest[:8], 16) % 10000 < threshold:
            validation.append(example)
        else:
            training.append(example)
    return training, validation


def write_jsonl(path, examples):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as stream:
        for example in examples:
            stream.write(json.dumps({"messages": example["messages"]}, ensure_ascii=False) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    project_root = Path(__file__).resolve().parent.parent
    parser.add_argument("--dataset", type=Path, default=project_root / "data" / "pantun.json")
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parent / "data")
    parser.add_argument("--validation-percent", type=float, default=5)
    args = parser.parse_args()
    if not 1 <= args.validation_percent <= 20:
        parser.error("--validation-percent must be between 1 and 20")

    records = json.loads(args.dataset.read_text(encoding="utf-8"))
    examples, skipped = build_examples(records)
    training, validation = split_examples(examples, args.validation_percent)
    if not training or not validation:
        parser.error("The dataset must produce both training and validation examples")

    write_jsonl(args.output / "train.jsonl", training)
    write_jsonl(args.output / "validation.jsonl", validation)
    report = {
        "source": str(args.dataset.resolve()),
        "unique_labeled_examples": len(examples),
        "training_examples": len(training),
        "validation_examples": len(validation),
        **skipped,
        "review_required": True,
        "note": "Verify theme labels and poem quality against source material before training.",
    }
    (args.output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
