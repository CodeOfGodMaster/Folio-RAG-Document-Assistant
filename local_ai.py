"""Optional CPU-only embeddings and short answers. Downloads are explicit."""

import hashlib
import os
import re
from pathlib import Path
from threading import Lock

import httpx

CACHE = Path(os.environ.get("FOLIO_MODELS", Path(__file__).parent / ".models"))
MINI = "sentence-transformers/all-MiniLM-L6-v2/resolve/1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
FLAN = "Xenova/flan-t5-small/resolve/311454e83bc784267fd7eef5940ee854144abbec"
FILES = {
    "tokenizer.json": (
        MINI + "/tokenizer.json",
        "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
    ),
    "model_qint8_arm64.onnx": (
        MINI + "/onnx/model_qint8_arm64.onnx",
        "4278337fd0ff3c68bfb6291042cad8ab363e1d9fbc43dcb499fe91c871902474",
    ),
    "flan/tokenizer.json": (
        FLAN + "/tokenizer.json",
        "d7af4599a1914d04aaf44839418757f40ccca4c78033edeba369484978378335",
    ),
    "flan/encoder_model_quantized.onnx": (
        FLAN + "/onnx/encoder_model_quantized.onnx",
        "968ce399b8dcdfd4c36833db51e9f78f327f7272ee9e2777fc2b3c8693208e90",
    ),
    "flan/decoder_model_quantized.onnx": (
        FLAN + "/onnx/decoder_model_quantized.onnx",
        "7f090cbd1281a9c896a070b424ceb18df45da6e78d16895a14c72387708db216",
    ),
}


def valid(path, digest):
    if not path.is_file():
        return False
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() == digest


def download():
    for name, (url, digest) in FILES.items():
        path = CACHE / name
        if valid(path, digest):
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        print("Downloading", name, flush=True)
        temp = path.with_suffix(".part")
        try:
            with httpx.stream(
                "GET",
                "https://huggingface.co/" + url,
                follow_redirects=True,
                timeout=90,
            ) as response:
                response.raise_for_status()
                with temp.open("wb") as out:
                    for block in response.iter_bytes():
                        out.write(block)
            if not valid(temp, digest):
                raise ValueError(f"File check failed for {name}")
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


class LocalAI:
    def __init__(self):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        for name, (_, digest) in FILES.items():
            if not valid(CACHE / name, digest):
                raise RuntimeError("Missing or damaged model. Run bash start.sh --ai")
        os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        opts.inter_op_num_threads = 1

        def session(file):
            return ort.InferenceSession(
                str(CACHE / file), sess_options=opts, providers=["CPUExecutionProvider"]
            )

        self.mini = session("model_qint8_arm64.onnx")
        self.tok = Tokenizer.from_file(str(CACHE / "tokenizer.json"))
        self.tok.enable_truncation(max_length=256)
        self.tok.enable_padding()
        self.encoder = session("flan/encoder_model_quantized.onnx")
        self.decoder = session("flan/decoder_model_quantized.onnx")
        self.t5 = Tokenizer.from_file(str(CACHE / "flan/tokenizer.json"))
        self.t5.no_padding()
        self.t5.no_truncation()
        self.lock = Lock()

    def embed(self, texts):
        import numpy as np

        result = []
        for start in range(0, len(texts), 16):
            tokens = self.tok.encode_batch(texts[start : start + 16])
            ids = np.asarray([t.ids for t in tokens], dtype=np.int64)
            mask = np.asarray([t.attention_mask for t in tokens], dtype=np.int64)
            states = self.mini.run(
                ["last_hidden_state"],
                dict(
                    input_ids=ids,
                    attention_mask=mask,
                    token_type_ids=np.zeros_like(ids),
                ),
            )[0]
            vec = (states * mask[:, :, None]).sum(axis=1) / mask.sum(
                axis=1, keepdims=True
            )
            vec /= np.maximum(np.linalg.norm(vec, axis=1, keepdims=True), 1e-9)
            result.extend(vec.tolist())
        return result

    def answer(self, question, passage):
        """Return a generated span only when it occurs verbatim in the evidence."""
        import numpy as np

        prompt = f"Answer the question using the context.\nContext: {passage}\nQuestion: {question}\nAnswer:"
        tokens = self.t5.encode(prompt).ids
        if len(tokens) > 512:
            return None
        ids = np.array([tokens], dtype=np.int64)
        mask = np.ones_like(ids)
        with self.lock:
            states = self.encoder.run(
                ["last_hidden_state"], dict(input_ids=ids, attention_mask=mask)
            )[0]
            seq = [0]
            for _ in range(40):
                logits = self.decoder.run(
                    ["logits"],
                    dict(
                        input_ids=np.array([seq], dtype=np.int64),
                        encoder_attention_mask=mask,
                        encoder_hidden_states=states,
                    ),
                )[0]
                token = int(np.argmax(logits[0, -1]))
                if token == 1:
                    break
                seq.append(token)
            else:
                return None
        answer = (
            self.t5.decode(seq[1:], skip_special_tokens=True)
            .strip()
            .strip('"')
            .rstrip(".")
        )
        # An isolated word or number can be ambiguous. Keep the full context.
        if (
            len(answer.split()) < 2
            or len(answer) > 110
            or len(answer) >= 0.85 * len(passage)
        ):
            return None
        if re.match(
            r"(?i)^(who|can|is|does|do|should|may|are|must)\b", question.strip()
        ):
            return None
        found = re.search(r"(?<![\w$])" + re.escape(answer) + r"(?!\w)", passage, re.I)
        return found.group() if found else None


if __name__ == "__main__":
    try:
        download()
    except (OSError, httpx.HTTPError, ValueError) as exc:
        raise SystemExit(
            "Model download failed ("
            + type(exc).__name__
            + "). Retry or run bash start.sh for keyword mode."
        )
