import * as ort from "./ort.wasm.min.mjs";
import { Tokenizer } from "./tokenizers.min.mjs";
ort.env.wasm.numThreads = 1;
ort.env.wasm.proxy = false;
let mini, t5;
const tensor = (ids) =>
  new ort.Tensor("int64", BigInt64Array.from(ids, BigInt), [1, ids.length]);
const session = (buf) =>
  ort.InferenceSession.create(new Uint8Array(buf), {
    executionProviders: ["wasm"],
  });
async function load(path, digest) {
  const r = await fetch(new URL(path, import.meta.url), {
    credentials: "same-origin",
    referrerPolicy: "no-referrer",
  });
  if (!r.ok) throw Error("Model unavailable");
  const buf = await r.arrayBuffer();
  if (digest) {
    const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", buf));
    if (
      Array.from(hash, (n) => n.toString(16).padStart(2, "0")).join("") !==
      digest
    )
      throw Error("Model check failed");
  }
  return buf;
}
function tokenizer(bytes) {
  return new Tokenizer(JSON.parse(new TextDecoder().decode(bytes)), {});
}
export async function embed(input) {
  if (!mini) {
    const [model, vocab] = await Promise.all([
      load("model_qint8_arm64.onnx"),
      load("tokenizer.json"),
    ]);
    mini = { model: await session(model), tok: tokenizer(vocab) };
  }
  const ids = mini.tok
    .encode(input.replace(/work from home/gi, "work remotely"))
    .ids.slice(0, 256);
  const { last_hidden_state: h } = await mini.model.run({
    input_ids: tensor(ids),
    attention_mask: tensor(ids.map(() => 1)),
    token_type_ids: tensor(ids.map(() => 0)),
  });
  const pooled = Array(384).fill(0);
  for (let i = 0; i < h.data.length; i++) pooled[i % 384] += h.data[i];
  const mag = Math.hypot(...pooled) || 1;
  return pooled.map((v) => v / mag);
}
export async function span({ input, quote, files }) {
  if (/^(who|can|is|does|do|should|may|are|must)\b/i.test(input)) return null;
  if (!t5) {
    const [vocab, enc, dec] = await Promise.all(
      [
        "tokenizer.json",
        "encoder_model_quantized.onnx",
        "decoder_model_quantized.onnx",
      ].map((f) => load(...files[f])),
    );
    t5 = {
      tok: tokenizer(vocab),
      enc: await session(enc),
      dec: await session(dec),
    };
  }
  const prompt =
    "Answer the question using the context.\nContext: " +
    quote +
    "\nQuestion: " +
    input +
    "\nAnswer:";
  const ids = t5.tok.encode(prompt).ids;
  if (ids.length > 512) return null;
  const mask = tensor(ids.map(() => 1));
  const { last_hidden_state: h } = await t5.enc.run({
    input_ids: tensor(ids),
    attention_mask: mask,
  });
  const seq = [0];
  for (let i = 0; i < 40; i++) {
    const { logits } = await t5.dec.run({
      input_ids: tensor(seq),
      encoder_attention_mask: mask,
      encoder_hidden_states: h,
    });
    const width = logits.dims[2],
      start = logits.data.length - width;
    let best = 0;
    for (let j = 1; j < width; j++)
      if (logits.data[start + j] > logits.data[start + best]) best = j;
    if (best === 1) {
      const answer = t5.tok
        .decode(seq.slice(1), { skip_special_tokens: true })
        .trim()
        .replace(/^"|"$/g, "")
        .replace(/\.+$/, "");
      if (
        answer.split(/\s+/).length < 2 ||
        answer.length > 110 ||
        answer.length >= quote.length * 0.85
      )
        return null;
      const at = quote.toLowerCase().indexOf(answer.toLowerCase());
      if (
        at < 0 ||
        /[\w$]/.test(quote[at - 1] || "") ||
        /\w/.test(quote[at + answer.length] || "")
      )
        return null;
      return quote.slice(at, at + answer.length);
    }
    seq.push(best);
  }
  return null;
}
