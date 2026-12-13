"""SigLIP embeddings in the Kokoro environment. usage: siglip_runner.py request.json
request: {"model": dir, "images": [paths], "texts": [strings]} -> prints {"images": [...], "texts": [...], "scale", "bias"}.
Images arrive as raw 224x224 RGB24 files (siglip.py resizes them bicubically with FFmpeg, as SiglipImageProcessor does);
here they are rescaled to [0, 1] and normalized with mean 0.5 and std 0.5, the model's preprocessing config."""
import json
import sys

import torch
import re
import string
from pathlib import Path

import sentencepiece
from transformers import AutoModel

request = json.load(open(sys.argv[1], encoding="utf-8"))
torch.set_num_threads(max(1, min(8, torch.get_num_threads())))
model = AutoModel.from_pretrained(request["model"], local_files_only=True).eval()
# SiglipTokenizer's steps without its protobuf requirement: lowercase, drop punctuation, collapse spaces, SentencePiece
# pieces with the word-start prefix, then </s>; truncated to 63 pieces plus </s> and padded with </s> to 64.
spm = sentencepiece.SentencePieceProcessor(model_file=str(Path(request["model"]) / "spiece.model"))
EOS = spm.piece_to_id("</s>")


def token_ids(text):
    text = re.sub(r"\s+", " ", text.lower().translate(str.maketrans("", "", string.punctuation))).strip()
    ids = spm.encode(text)[:63] + [EOS]
    return ids + [EOS] * (64 - len(ids))


def norm(x):
    return (x / x.norm(dim=-1, keepdim=True)).tolist()


images, texts = [], []
with torch.inference_mode():
    for i in range(0, len(request["images"]), 8):
        raw = [open(p, "rb").read() for p in request["images"][i:i + 8]]
        if any(len(r) != 224 * 224 * 3 for r in raw):
            raise ValueError("Expected 224x224 RGB24 images")
        pixels = torch.stack([torch.frombuffer(bytearray(r), dtype=torch.uint8).view(224, 224, 3).permute(2, 0, 1) for r in raw])
        images += norm(model.get_image_features(pixel_values=(pixels.float() / 255 - .5) / .5))
    for i in range(0, len(request["texts"]), 32):
        batch = request["texts"][i:i + 32]
        texts += norm(model.get_text_features(input_ids=torch.tensor([token_ids(t) for t in batch])))
print(json.dumps({"images": [[round(v, 5) for v in row] for row in images], "texts": [[round(v, 5) for v in row] for row in texts],
                  "scale": float(model.logit_scale.exp()), "bias": float(model.logit_bias)}))
