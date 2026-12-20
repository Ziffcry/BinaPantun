"""Fine-tune Gemma 3 4B with QLoRA on prepared Bina Pantun JSONL data."""
import argparse
import os
from pathlib import Path


MODEL_ID = "google/gemma-3-4b-it"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    training_dir = Path(__file__).resolve().parent
    parser.add_argument("--data-dir", type=Path, default=training_dir / "data")
    parser.add_argument("--output-dir", type=Path, default=training_dir / "gemma3-4b-pantun-lora")
    parser.add_argument("--model", default=MODEL_ID)
    parser.add_argument("--epochs", type=float, default=2)
    parser.add_argument("--pilot", action="store_true", help="Run 30 optimizer steps and save every 5.")
    args = parser.parse_args()

    train_file = args.data_dir / "train.jsonl"
    validation_file = args.data_dir / "validation.jsonl"
    if not train_file.is_file() or not validation_file.is_file():
        parser.error("Run prepare_finetune.py first to create train.jsonl and validation.jsonl")

    import torch
    from datasets import load_dataset
    from peft import LoraConfig
    from transformers import AutoModelForImageTextToText, AutoProcessor, BitsAndBytesConfig
    from trl import SFTConfig, SFTTrainer

    if not torch.cuda.is_available():
        raise RuntimeError("A CUDA GPU is required for this QLoRA setup. A hosted GPU notebook is an option.")

    compute_dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
    quantization = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_use_double_quant=True,
        bnb_4bit_compute_dtype=compute_dtype,
    )
    model = AutoModelForImageTextToText.from_pretrained(
        args.model,
        device_map="auto",
        torch_dtype=compute_dtype,
        attn_implementation="eager",
        quantization_config=quantization,
    )
    model.config.use_cache = False
    processor = AutoProcessor.from_pretrained(args.model)
    processor.tokenizer.padding_side = "right"

    data = load_dataset(
        "json",
        data_files={"train": str(train_file), "validation": str(validation_file)},
    )
    resume_from = None
    callbacks = []
    if args.pilot:
        from transformers import TrainerCallback

        class MarkComplete(TrainerCallback):
            def on_save(self, args, state, control, **kwargs):
                checkpoint = Path(args.output_dir) / f"checkpoint-{state.global_step}"
                (checkpoint / "save-complete").touch()

        callbacks.append(MarkComplete())
        saved = [path.parent for path in args.output_dir.glob("checkpoint-*/save-complete")]
        if saved:
            resume_from = str(max(saved, key=lambda path: int(path.name.split("-")[-1])))
            print(f"Resuming from {resume_from}", flush=True)
        count = min(32, len(data["validation"]))
        data["validation"] = data["validation"].shuffle(seed=42).select(range(count))
    args.output_dir.mkdir(parents=True, exist_ok=True)
    trainer = SFTTrainer(
        model=model,
        args=SFTConfig(
            output_dir=str(args.output_dir),
            num_train_epochs=args.epochs,
            per_device_train_batch_size=1,
            per_device_eval_batch_size=1,
            gradient_accumulation_steps=8,
            gradient_checkpointing=True,
            gradient_checkpointing_kwargs={"use_reentrant": False},
            learning_rate=2e-4,
            max_steps=30 if args.pilot else -1,
            logging_steps=1 if args.pilot else 20,
            disable_tqdm=args.pilot,
            eval_strategy="epoch",
            save_strategy="steps" if args.pilot else "epoch",
            save_steps=5 if args.pilot else 500,
            save_total_limit=2,
            bf16=compute_dtype == torch.bfloat16,
            fp16=compute_dtype == torch.float16,
            max_length=512,
            report_to="none",
            dataset_kwargs={"skip_prepare_dataset": False},
        ),
        callbacks=callbacks,
        train_dataset=data["train"],
        eval_dataset=data["validation"],
        processing_class=processor,
        peft_config=LoraConfig(
            r=16,
            lora_alpha=16,
            lora_dropout=0.05,
            bias="none",
            task_type="CAUSAL_LM",
            target_modules="all-linear",
        ),
    )
    trainer.train(resume_from_checkpoint=resume_from)
    trainer.save_model(str(args.output_dir))
    processor.save_pretrained(str(args.output_dir))
    if args.pilot:
        (args.output_dir / "pilot-complete").touch()
    print(f"Saved LoRA adapter to {args.output_dir.resolve()}")
    print("Set GEMMA_MODEL to the base model and GEMMA_ADAPTER to this folder when running Bina Pantun.")


if __name__ == "__main__":
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    main()
