"""Run Patram 1.5 with Hugging Face Transformers (GPU side).

Greedy decoding, as the model card recommends. Every call also returns per-token log-probabilities
of the generated answer: one of the trust signals for the accept / review / abstain decision.
"""
from __future__ import annotations

import time

import torch
from PIL import Image

MODEL_ID = "bharatgenai/Patram1.5-7B"


def _split_map(model_id: str, dtype, token: str | None, first_gpu_layers: int | None = None) -> dict:
    """Explicit two-GPU placement: everything up to the middle decoder layer on GPU 0, the rest on GPU 1.

    Written out rather than device_map="auto" so that the image features and the text embeddings they
    are merged into always share a device; the merge happens in the model's custom code.
    """
    from accelerate import init_empty_weights
    from transformers import AutoConfig, AutoModelForImageTextToText
    from torch import nn
    cfg = AutoConfig.from_pretrained(model_id, trust_remote_code=True, token=token)
    with init_empty_weights():
        meta = AutoModelForImageTextToText.from_config(cfg, trust_remote_code=True, torch_dtype=dtype)
    lists = [(len(m), n) for n, m in meta.named_modules()
             if isinstance(m, nn.ModuleList) and "vision" not in n and "adapter" not in n]
    n_layers, layers_name = max(lists)
    k = first_gpu_layers or n_layers // 2
    dmap, passed = {}, False

    def walk(mod, prefix):
        nonlocal passed
        for name, _ in mod.named_parameters(recurse=False):
            dmap[prefix + name] = 1 if passed else 0
        for name, child in mod.named_children():
            full = prefix + name
            if full == layers_name:
                for i in range(n_layers):
                    dmap[f"{full}.{i}"] = 0 if i < k else 1
                passed = True
            elif layers_name.startswith(full + "."):
                walk(child, full + ".")
            elif "vision" in full or "adapter" in full or "embed" in name or "wte" in name or "rotary" in name:
                dmap[full] = 0
            else:
                dmap[full] = 1 if (passed or "lm_head" in name or "norm" in name) else 0

    walk(meta, "")
    return dmap


def load(model_id: str = MODEL_ID, token: str | None = None, device: str = "cuda:0", quant: str = "auto"):
    """quant: "none" (full precision), "4bit", or "auto".

    Full precision needs one 20 GB+ GPU or two smaller ones (e.g. Kaggle's 2x T4), which are then
    used together. "auto" picks full precision whenever that fits, else 4-bit.
    model.patram_precision records what was actually used; report it with every result, because
    4-bit numbers are not the full-precision baseline.
    """
    from transformers import AutoModelForImageTextToText, AutoProcessor
    gib = torch.cuda.get_device_properties(device).total_memory / 2**30
    two = gib < 20 and torch.cuda.device_count() >= 2
    if quant == "auto":
        quant = "none" if gib >= 20 or two else "4bit"
    # T4 has no native bfloat16
    dtype = torch.bfloat16 if torch.cuda.get_device_capability(device)[0] >= 8 else torch.float16
    kw, device_map = {}, device
    if quant == "4bit":
        from transformers import BitsAndBytesConfig
        kw["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True,
            bnb_4bit_compute_dtype=dtype,
            # The vision tower casts pixels to its weight dtype, so it must not be stored as 4-bit ints.
            llm_int8_skip_modules=["vision_tower", "adapter", "lm_head"])
    elif two:
        device_map = _split_map(model_id, dtype, token)
        print("two-GPU placement:", {d: [k for k, v in device_map.items() if v == d] for d in (0, 1)})
    processor = AutoProcessor.from_pretrained(model_id, trust_remote_code=True, token=token)
    model = AutoModelForImageTextToText.from_pretrained(
        model_id, trust_remote_code=True, torch_dtype=dtype, device_map=device_map, token=token, **kw
    ).eval()
    model.patram_input_device = "cuda:0" if isinstance(device_map, dict) else device
    model.patram_precision = f"{quant}/{str(dtype).split('.')[-1]}" + ("/2gpu" if isinstance(device_map, dict) else "")
    used = [round(torch.cuda.memory_allocated(i) / 2**30, 1) for i in range(torch.cuda.device_count())]
    print(f"Patram loaded: precision {model.patram_precision}, GiB in use per GPU {used}")
    return model, processor


def _inputs(processor, image: Image.Image, prompt: str, device):
    """Same construction as examples/inference_hf.py in the model repository."""
    messages = [{"role": "user", "content": [{"type": "image"}, {"type": "text", "text": prompt}]}]
    text = processor.tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    return processor(text=text, images=[image], return_tensors="pt").to(device)


@torch.inference_mode()
def ask(model, processor, image: Image.Image | str, prompt: str, max_new_tokens: int = 1024) -> dict:
    if isinstance(image, str):
        image = Image.open(image).convert("RGB")
    inputs = _inputs(processor, image, prompt, getattr(model, "patram_input_device", model.device))
    for k, v in list(inputs.items()):  # match pixel values to the model's half precision
        if torch.is_tensor(v) and v.is_floating_point():
            inputs[k] = v.to(model.dtype)
    t0 = time.time()
    out = model.generate(**inputs, max_new_tokens=max_new_tokens, do_sample=False,
                         output_scores=True, return_dict_in_generate=True)
    dt = time.time() - t0
    n_in = inputs["input_ids"].shape[1]
    seqs = out.sequences
    # Some custom generate() implementations return only the new tokens; handle both.
    gen = seqs[0, n_in:] if seqs.shape[1] > n_in else seqs[0]
    # Fail loudly here: a silent default would look like perfect confidence.
    assert len(out.scores) == len(gen), f"{len(out.scores)} scores for {len(gen)} tokens"
    tok = getattr(processor, "tokenizer", processor)
    ids = gen.tolist()
    logprobs, alts = [], {}
    for i, (s, t) in enumerate(zip(out.scores, ids)):
        lp = torch.log_softmax(s[0].float(), -1)
        logprobs.append(lp[t])
        if lp[t] < -0.01:  # keep the runners-up wherever the model hesitated at all
            top = torch.topk(lp, 5)
            alts[str(i)] = [[tok.decode([j]), round(v, 4)] for j, v in zip(top.indices.tolist(), top.values.tolist())]
    logprobs = torch.stack(logprobs)
    # NaN/inf means the half-precision run overflowed; such an answer must never be recorded as valid.
    assert torch.isfinite(logprobs).all(), "non-finite log-probabilities"
    pieces = [tok.decode([t]) for t in ids]
    return {
        "text": tok.decode(gen, skip_special_tokens=True),
        "tokens": pieces,
        "logprobs": [round(float(x), 4) for x in logprobs.tolist()],
        "alternatives": alts,
        "n_input_tokens": int(n_in),
        "n_output_tokens": int(gen.shape[0]),
        "truncated": int(gen.shape[0]) >= max_new_tokens,
        "seconds": round(dt, 2),
        "precision": getattr(model, "patram_precision", "unknown"),
    }
