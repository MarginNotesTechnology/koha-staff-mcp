# Local open-source AI: Margin Notes Koha MCP

This release includes its own natural-language command-line client. It uses Ollama's local inference server and an Apache-2.0 open-weight Qwen model, **Qwen3-4B-Instruct-2507** (quantized Q4_K_M), via native tool calling. The model and runner are not bundled; the model download is about 2.5 GB. Additional RAM/disk are needed for model execution and context; 8 GB or more of available system memory is a reasonable starting point, more is better. Exact speed and memory depend on hardware, and smaller models can make mistakes. No hosted model account or cloud API key is needed.

## 1. Install locally (macOS/Linux)

Install Ollama from its official [download page](https://ollama.com/download). Quit the background Ollama app/server if it is already running, then run:

    OLLAMA_NO_CLOUD=1 OLLAMA_HOST=127.0.0.1:11434 ollama serve

Keep that terminal running. In another terminal:

    ollama pull qwen3:4b-instruct-2507-q4_K_M
    ollama list

Confirm the exact named model is installed. This downloads public model weights once. The runner only calls a fixed loopback URL, fixed local model tag and native chat API; it cannot choose a cloud tag, use remote model endpoints, supply an API key or use proxies/redirects. The Ollama server must actually be local, cloud-disabled, and serving the trusted official weights. Follow [Ollama's local-only FAQ](https://docs.ollama.com/faq) and verify startup logs say cloud disabled. The same FAQ documents persistent local-only settings via `~/.ollama/server.json` containing `{"disable_ollama_cloud":true}`; restart Ollama after changes. Do not expose Ollama's port on public/shared networks. For Windows set the environment variables in PowerShell before running `ollama serve`; see official install directions.

## 2. Launch the fictional demo

Extract the edition's ZIP, open the project directory in a terminal, then run:

    python3 -m venv .venv
    source .venv/bin/activate
    python -m pip install -r requirements.txt
    python local_chat.py

On Windows use the appropriate venv activation and Python executable. The CLI defaults to mock mode regardless of any live-mode environment variables. You do not install a Koha instance, enter API credentials, or contact a real library to use the mock. When you type a question, the client sends it only to the local Ollama model. The model asks for approved MCP tools; the client executes valid calls against its own local MCP subprocess, then returns tool results to the same local model for the answer. Staff and patron use separate edition files, separate processes and fixed tool allowlists. The patron client never registers or exposes staff-only tools.

Example queries are in the edition README. Type `/quit` to exit. Every question is independent so the prototype does not retain private reading data between questions; repeat necessary title/branch context. No application transcript is saved. A terminal's scrollback, operating system or Ollama logs/memory are separate from this application; avoid debug settings, use authorized isolated staff devices, and clear sensitive screen output as appropriate. Do not use the staff edition on unattended public devices.

## 3. Patron cover photo (patron edition only)

For text descriptions, ask a normal question. For a real image, type `/image` and enter the path to your deliberately selected local JPEG, PNG or WebP image (2 MB maximum). The path and image are not sent to the language model; the local client passes the uploaded image bytes directly to the local MCP's vision search tool. The terminal shows text results/cover links, not rendered thumbnails. The optional OpenCLIP setup and catalog image policy remain in the patron README; mock cover search is toy similarity, not real visual AI. To see the fictional self-account demo, launch `python local_chat.py --demo-reader`. The regular public mode never reads real accounts.

## 4. Authorized test system only

Read the edition README for exact Koha version-based routes, permissions, credentials, reports and privacy requirements. Only after staging and authorization, supply that edition's operator-controlled environment and run:

    python local_chat.py --live

The staff edition targets an authorized staff Koha origin; the patron edition's live flag targets a public catalog only. The live flag is explicit; the default remains fictional. Use a separate locked-down OS session for staff. Never put credentials into questions, shell arguments, or configuration shipped with the package.

Koha and public metadata services are separate from local AI: when configured, authorized Koha API calls, optional public Wikidata series authority, and approved Open Library thumbnail lookup can use their fixed HTTPS destinations. They do not send prompts or patron records to hosted AI. Use local curated bibliographies for full offline mode.

## 5. Verification and limitations

The bundled tests exercise the actual MCP SDK subprocess (mock Koha) with simulated Ollama tool-call messages. They confirm the integration, correct edition tool names, schema and argument validation, rejection of wrong/unknown/write tools, local URL and no authentication headers, bounded loop, and no persisted app conversation. The runner uses fixed parameters, never accepts model-origin file paths, and will not pass model-origin image payloads. It does not magically make a local model accurate or invulnerable to prompt injection; always verify factual answers and critically assess report output. The model itself cannot change Koha, call arbitrary network destinations, execute arbitrary SQL, or read files. Treat all tool output as untrusted data.

The Ollama executable/model weights were not installed on the testing machine. Actual inference, tool-selection reliability, throughput/memory, and natural-language accuracy require a real local run. Results do not establish compatibility with a live Koha installation or real patron accounts. No real Koha, cloud model, credentials or patron records were used.

Official references:
- [Ollama quickstart](https://docs.ollama.com/quickstart)
- [Ollama tool calling](https://docs.ollama.com/capabilities/tool-calling)
- [Ollama chat API](https://docs.ollama.com/api/chat)
- [Ollama model listing, exact 4B tag](https://ollama.com/library/qwen3:4b-instruct-2507-q4_K_M)
- [Official Qwen model card and Apache-2.0 license](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507)
- [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)
