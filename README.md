# Folio · A document assistant with page citations

Ask a question about a policy, then open the page that supports the answer. Folio combines MiniLM semantic search and keyword matching in an embedded Qdrant vector database. A small FLAN-T5 model can pull a short answer from the strongest passage. Both models run on your CPU. FastAPI serves the browser interface and API. You can optionally enable an OpenAI model to summarize the retrieved evidence.

**[Watch the 32-second demo](docs/folio-demo.mp4)** · [Run the sample library with Docker](DEPLOYMENT.md)

![Folio showing the answer to a travel policy question and its page reference](docs/workspace.png)

[Highlighted source](docs/evidence.png) · [Mobile view](docs/mobile.png) · [Retrieval code](search.py) · [Test cases](test_folio.py)

## Start the personal app on macOS

Install **Python 3.12** from [Python.org](https://www.python.org/downloads/macos/) or with `brew install python@3.12`. Open Terminal in the extracted project folder and run the following command.

```bash
bash start.sh --ai
```

The first run creates a virtual environment, installs dependencies and downloads about 120 MB of model files from Hugging Face into `.models/`. Folio checks each download against a pinned SHA-256 digest. Later runs reuse these files. Open [Folio](http://127.0.0.1:8000) after the server starts. Press Control+C to stop. Local inference requires no API key, GPU or Docker. For a lighter installation with keyword search only, run `bash start.sh`.

## Compare the modes

Ask **“How much can I spend on dinner while traveling?”** The travel policy says “daily meal allowance.” Try the same question in the three local modes using the selector at the top right.

| Mode | Result on the included sample library |
| --- | --- |
| Keyword search | No strong match for the question's terms |
| Hybrid search | Matches the meal policy on page 2 of Travel and Expenses |
| Local AI | Suggests **$75 per person** and shows the supporting paragraph |
| OpenAI (optional) | Requests a summary from the OpenAI Responses API when explicitly selected |

Local AI uses a small model tuned for short English questions. Check the paragraph for exceptions. The source quotes are text extracted from the document, so formatting can differ from the PDF.


<details>
<summary>Manual keyword-only setup for Python 3.12 on macOS or Linux</summary>

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

</details>

## A one-minute walkthrough

1. **Check a number.** The sample question asks for the daily meal allowance. Click **Page 2** to see the $75 limit and the exclusions in [Travel and Expenses](samples/Travel%20and%20Expenses.pdf).
2. **Switch topics.** Click **Lost laptop**. The [Security Playbook](samples/Security%20Playbook.pdf) says to report the loss within 15 minutes.
3. **Check the boundary.** Ask “What is our dental insurance deductible?” The sample library contains no matching evidence.
4. **Bring a file.** Add a trusted text PDF, UTF-8 TXT or Markdown file. The library selects that file automatically. Ask about a phrase in it. Open the file with its chevron to browse pages or remove it.

All three sample handbooks describe a fictional company. The reader shows normalized text and PDF page numbers. For text files, form feeds mark page boundaries. Scans need OCR first.

## How an answer is built

```mermaid
flowchart TD
  A[PDF or text] --> B[Page extraction and passage splitting]
  B --> C[Qdrant sparse and dense vectors]
  D[Question and optional document filter] --> C
  C --> E{Enough evidence?}
  E -->|No| F[No strong match]
  E -->|Yes| G[Up to three passages]
  G --> H[Local excerpt]
  G --> K[Local FLAN-T5 and span check]
  K --> J[Highlighted page]
  G -->|Explicit opt-in| I[OpenAI summary]
  H --> J[Highlighted page]
  I --> J
```

- **Indexing.** The server splits text into passages of at most 540 characters without crossing pages. It builds normalized sparse TF-IDF vectors. With `--ai`, it also mean-pools token embeddings from [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) into 384-dimensional vectors. The encoder uses at most 256 tokens per passage.
- **Retrieval.** Qdrant queries up to six keyword matches and eight semantic neighbors, with the same document filter. Keyword hits need a minimum score and term coverage. Semantic hits can qualify independently at a cosine similarity of 0.48. The ranking weights semantic similarity at 85% and qualified keyword scores at 15%. These are prototype heuristics, not confidence or accuracy measurements.
- **Local answers.** [FLAN-T5 Small](https://huggingface.co/Xenova/flan-t5-small) proposes a span from the top match. The app checks that the span occurs in the source and falls back to the whole passage for ambiguous short fragments, some question types and unsuccessful generations. A quoted phrase can still be misleading. Always verify the highlighted context.
- **Optional cloud answers.** The model receives the question and up to three passages. It can select one source or abstain. The server rejects out-of-range source IDs. A valid citation cannot guarantee an accurate summary.

Model files are downloaded separately. [local_ai.py](local_ai.py) lists the model revisions, file digests and ONNX Runtime inference steps.

## Optional OpenAI configuration

Use a separately billed API key. ChatGPT Plus does not include API credit. In macOS Terminal with zsh, stop the server, then run the following from this folder.

```zsh
read -s "OPENAI_API_KEY?API key (hidden): "
export OPENAI_API_KEY
bash start.sh
```

Open the top-right mode selector and choose **OpenAI**. Only enable this for material you may share externally. The default model is `gpt-4.1-mini`. Set `FOLIO_MODEL` to choose another compatible Responses API model. The request sets `store` to false. Local mode remains the default after a page reload. Run `unset OPENAI_API_KEY` after stopping the server. Never commit the key.

## Check the results

```bash
.venv/bin/python -m unittest -v
# Include the installed local models after the first --ai launch
FOLIO_AI=1 .venv/bin/python -m unittest -v
```

The original checks cover ten questions with known answers and two outside the sample library. The local AI suite reruns those and adds six paraphrases and two more out-of-scope questions. Some cases guided tuning. These 20 prompts exercise retrieval and abstention, without measuring general model accuracy. The positive cases check the top document, page, expected phrase and exact presence of the excerpt on that page. These are small regression checks on the bundled examples. Additional tests cover uploads, deletion, filtering, origin checks and simulated model responses. No paid request is made by the tests.

### API example

With the server running, try this in a second terminal. The [API explorer](http://127.0.0.1:8000/docs) lists all endpoints.

```bash
curl http://127.0.0.1:8000/api/ask -H 'Content-Type: application/json' \
  -d '{"question":"What is the hotel limit?","scope":"travel"}'
```

## Deployment limits

Folio is a **single-user portfolio demo** with no authentication or user isolation. Keep it on loopback with one worker and use only trusted files. Extracted upload text is saved unencrypted in `.folio/` and excluded by `.gitignore`. Removing an upload deletes the local JSON file and rebuilds the in-memory index. Questions stay in the current browser tab in local mode. Avoid uploading confidential information.

Limits are 20 uploaded files, 5 MB, 80 pages and 200,000 characters per file, plus 3,000 passages and 80,000 unique terms across the library. For multi-user use, add authentication, access controls, isolated file processing, quotas and a retention policy before deployment.

Built for [Akshay Ladha’s AI/ML portfolio](https://www.linkedin.com/in/akshayladha/).
