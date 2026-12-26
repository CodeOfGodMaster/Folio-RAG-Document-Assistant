# Folio · A document assistant with page citations

Ask a question about a policy, then open the page that supports the answer. Folio runs locally with Python, FastAPI and an embedded Qdrant vector database. You can optionally enable an OpenAI model to summarize the retrieved evidence.

![Folio showing the answer to a travel policy question and its page reference](docs/workspace.png)

[Highlighted source](docs/evidence.png) · [Mobile view](docs/mobile.png) · [Retrieval code](search.py) · [Test cases](test_folio.py)

## Start on macOS

Install **Python 3.12** from [Python.org](https://www.python.org/downloads/macos/) or with `brew install python@3.12`. Open Terminal in the extracted project folder and run the following command.

```bash
bash start.sh
```

The first run creates a virtual environment and downloads dependencies. Open [Folio](http://127.0.0.1:8000) after the server starts. Press Control+C to stop. No API key, Docker, GPU or model download is required for the local mode.

<details>
<summary>Manual setup for Python 3.12 on macOS or Linux</summary>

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
  B --> C[Sparse TF-IDF vectors in embedded Qdrant]
  D[Question and optional document filter] --> C
  C --> E{Enough matching terms?}
  E -->|No| F[No strong match]
  E -->|Yes| G[Up to three passages]
  G --> H[Local excerpt]
  G -->|Explicit opt-in| I[OpenAI summary]
  H --> J[Highlighted page]
  I --> J
```

- **Search.** The server splits text into passages of up to 540 characters without crossing pages. It normalizes terms and a small set of aliases, then compares unit-length sparse vectors by dot product. This favors specific terms. A paraphrase with different vocabulary can be missed.
- **Evidence.** The search checks the top six results against a similarity threshold and a minimum proportion of matching question terms. Partial matches can still be wrong. Local mode quotes the top passage directly and lists related matches.
- **Optional generation.** The model receives only the question and up to three passages. It can select one source or abstain. The server rejects out-of-range source IDs. A valid citation does not guarantee the summary is accurate, so check the original passage.

## Optional OpenAI configuration

Use a separately billed API key. ChatGPT Plus does not include API credit. In macOS Terminal with zsh, stop the server, then run the following from this folder.

```zsh
read -s "OPENAI_API_KEY?API key (hidden): "
export OPENAI_API_KEY
bash start.sh
```

Click **Local search → Enable AI answers**. Only enable this for material you may share externally. The default model is `gpt-4.1-mini`. Set `FOLIO_MODEL` to choose another compatible Responses API model. The request sets `store` to false. Local mode remains the default after a page reload. Run `unset OPENAI_API_KEY` after stopping the server. Never commit the key.

## Check the results

```bash
.venv/bin/python -m unittest -v
```

The included checks cover 10 positive questions and two questions outside the sample library. The positive cases check the top document, page, expected phrase and exact presence of the excerpt on that page. These are small regression checks on the bundled examples. Additional tests cover uploads, deletion, filtering, origin checks and simulated model responses. No paid request is made by the tests.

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
