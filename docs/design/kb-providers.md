# Knowledge base providers: vector stores and embedders

The owner, 2026-12-13: "Add vector DB providers - open source (install locally) and closed source, with the ability to run
embeddings." SharePoint stays plain search, read by the card as before. This is the design, the research behind it, what was built,
what is left, and how to try it.

## The design in one page

**One card, two choices.** The Knowledge base card already names where the documents are. Under *Search by meaning* it now picks:

- **the VECTOR STORE** - `store` in the card's config: `builtin` (Taskuary's SQLite, as before), `lancedb` (open source, installed and
  run by Taskuary on this machine), `qdrant` (his own Qdrant server, or Qdrant Cloud), `pinecone`, `azure_search`, `elastic` (Elastic Cloud
  or his own), `weaviate` (Weaviate Cloud or his own). Its address, index
  and key are the card's (`store_url`, `store_index`, `store_key` - the key sealed and write-only like every card secret).
- **the EMBEDDER** - the one the settings already name (`kb_semantic`, `kb_embed_url`, `kb_embed_model`) plus `kb_embed_card`: an AI
  card of his whose own address and key embed (OpenAI, Azure OpenAI, the HIPAA AI gateway, Gemini, Mistral, Cohere, Ollama, any
  OpenAI-compatible card). It is one fact: the same embedder serves textsim's "alike work", and Settings -> Assistant shows the same
  values the card writes. A card with no embeddings surface (Anthropic, ChatGPT sign-in, Vertex chat, Perplexity) is not offered, and
  if picked by hand is answered with the way on.

**One road for the data** (`taskuary/kbstores.py`):

1. `knowledge.reindex` walks the card's sources, `knowledge.extract` + `knowledge.chunk` make passages, the SQLite FTS5 index stores
   them, and kbembed embeds what is new into `kb_vec` - unchanged.
2. `kbstores.sync` then MIRRORS the card's passages into its store: deletes there what the index dropped, sends what the store does
   not hold as it reads now. A ledger, `kb_sync (Target, ChunkId, Hash)`, records what each target holds, with a hash of the passage
   and its document - so a reindex sends only what changed, and a chunk id SQLite reused for other text is sent again. The target is
   (card, store, where, model): switching the embedder or the model is a new target, re-embedded by the existing backfill and re-sent
   whole; switching the store re-sends the vectors already kept in `kb_vec`, with no embedding call at all.
3. A store that embeds server side (a Pinecone index with integrated embedding, `store_embeds`) is sent TEXT and no embedder runs.

**One search** (`kbstores.hybrid`, behind `knowledge.search`, which every caller already uses - the `search_knowledge` tool, the
`kb_search` report, `knowledge.block` for drafts and agents, the card's search box): the FTS5 keyword hits fused by reciprocal rank
with each card's store's nearest passages, one hit per document, each hit naming its document, path and source from the SQLite record.
The keyword side is always Taskuary's own FTS5, so "merged with keyword" holds for every store the same way; a store's own hybrid
(LanceDB FTS, Azure's text+vector) would duplicate it and is not used. The similarity floor (`kb_semantic_min`) applies to every
store (Azure's cosine score 1/(1+d) is turned back into the similarity first).

**Failure is said, never swallowed.** An embedder down, a key turned away (401/403), an index that is not there - each is answered in
words with the way on ("Pinecone turned the key away (401) - check the key on the Knowledge base card"). A reindex counts them into
its answer and the card's last run; a search falls back to the vectors kept on this machine and the keyword hits and says so in
`said`; a store that just failed is not asked again for two minutes (a triage's several searches pay its timeout once), and a
reindex it answers clears that at once. `search_knowledge` then answers in the one shape: done (the hits), not done (what could not be searched), next (go on with
these; the fix is on his Knowledge base card). With nothing wrong its answer is exactly as before.

**The local store: LanceDB.** Picked because it is the easiest to install unattended on Windows and macOS: one pip wheel per platform
(no compiler, no administrator, no Docker), embedded in the Taskuary process (no server, no port, no Windows firewall prompt, nothing
to supervise), Apache-2.0. It rides the road every optional package already takes (`deps.py`): picked on the card, the card's
packages (`deps.CARDS['knowledge']` -> `kbstores.packages`) are installed in the background on the kept-lists clock and on Connect,
into `~/.taskuary/packages` on the packaged build; a use before it lands waits for it, and one that failed raises `deps.Missing` -
which the card's Test turns into its Install button. The cost is size: about 100 MB (Windows) / 80 MB (macOS) for lancedb plus
pyarrow, once. Qdrant's single server binary (about 30 MB) was the runner-up: it is also a real "runs in the background" option, but
it needs a supervised process and a listening port; the `qdrant` store already speaks to it when he runs it himself.

### What leaves, and why no card (locked rule 9)

Rule 9 makes every write to a connector wait for his press, and names one exception: Taskuary's own store. The vector store he picks
ON THE KNOWLEDGE BASE CARD is that card's store - Taskuary's own index, kept where he chose - so its upserts and deletes are the card's
own job, exactly as a reindex writes the SQLite index today (`kb_reindex` is already in `scopes.OWN_STORE`). They run only on his
Reindex press and his scheduled `kb_reindex`, write only into the index/collection/namespace the card names, and only ever the card's
own passages. Nothing else is written anywhere: no service he did not pick on the card is called (pinned by a test that records every
host), the embedder is called only where he picked it, with text scrubbed of credentials (`redact.scrub`), and an agent's
`search_knowledge` is a read. A write to any OTHER service - a document an agent wants filed in a store, a Pinecone index he did not
set up as this card's - is a connector write like any other, and a card for his press. "He picked" holds in code: an agent's
session is refused a change to any card's config (`POST /api/connectors`), to the settings that name the embedder
(`PATCH /api/settings`) and a package install (`POST /api/deps/install`) - `guard.py`, pinned in `tests/test_kbstores.py`.

## The research (official docs, 2026-12-13)

**unconfirmed**. Versions and sizes were current on that date.

### (a) Open-source vector databases on one Windows/macOS machine (no admin, no Docker)

| Store | Install (size if stated) | Win / macOS | Runs as | Query API | Hybrid keyword+vector | Licence |
|---|---|---|---|---|---|---|
| **Qdrant server binary** | GitHub release v1.20.3: `qdrant-x86_64-pc-windows-msvc.zip` 31 MB, `qdrant-aarch64-apple-darwin.tar.gz` 28.5 MB, `qdrant-x86_64-apple-darwin.tar.gz` 32 MB. Unzip and run, no installer. [releases](https://github.com/qdrant/qdrant/releases/expanded_assets/v1.20.3) | Win x64; macOS arm64 + x64 | Server: REST :6333, gRPC :6334 ([quickstart](https://qdrant.tech/documentation/quickstart/)) | REST, e.g. `POST /collections/{c}/points/query`, or gRPC/SDKs | Yes: Query API `prefetch` (dense, sparse, or BM25 `{"text":..}` on a full-text-indexed payload) fused with RRF/DBSF ([hybrid](https://qdrant.tech/documentation/concepts/hybrid-queries/)) | Apache-2.0 ([LICENSE](https://raw.githubusercontent.com/qdrant/qdrant/master/LICENSE)) |
| **qdrant-client local mode** | `pip install qdrant-client`, then `QdrantClient(path=...)` or `":memory:"` | Pure Python. Wheel platforms **unconfirmed** | In-process, no server | Same Python client API as server mode | Same client API. Whether local mode implements BM25/fusion is **unconfirmed** | Apache-2.0. The README says local mode is for dev, prototyping and tests and that you move to a server to scale ([README](https://github.com/qdrant/qdrant-client)) |
| **Chroma PersistentClient** | `pip install chromadb` 1.5.9: win_amd64 wheel 23.5 MB, macOS arm64 21.7 MB, x64 22.6 MB ([PyPI](https://pypi.org/project/chromadb/)) | Yes / Yes | In-process (Python). `PersistentClient(path=...)`, defaults to `.chroma` ([clients](https://docs.trychroma.com/docs/run-chroma/clients)) | Python `collection.query(...)`. JS/Rust clients need a Chroma server | Locally: `where_document` `$contains` / `$regex` filters (case-sensitive) ([FTS](https://docs.trychroma.com/docs/querying-collections/full-text-search)). RRF hybrid with sparse/BM25 is documented under **Chroma Cloud** Search API ([hybrid](https://docs.trychroma.com/cloud/search-api/hybrid-search)). Local support is **unconfirmed** | Apache-2.0 (PyPI) |
| **LanceDB OSS** | `pip install lancedb` 0.42.1: `cp311-abi3-win_amd64` 100.1 MB, macOS arm64 80.7 MB ([PyPI](https://pypi.org/project/lancedb/)) | Yes / Yes (CPython 3.11+). A macOS x64 wheel is **unconfirmed** | In-process (embedded), data in a local directory | Python `table.search(...)` | Yes: create an `FTS()` index, then `search(query_type="hybrid")`. RRF is the default reranker ([hybrid](https://docs.lancedb.com/search/hybrid-search)) | Apache-2.0 (PyPI) |
| **Milvus Lite** | `pip install "pymilvus[milvus-lite]" milvus-lite`. Version 3.2.2 is a pure-Python rewrite: wheel 276.8 kB, pulls in `faiss-cpu` and `pyarrow` ([PyPI](https://pypi.org/project/milvus-lite/)) | macOS, Linux, **Windows** "where the Python deps are available". CI covers Windows only on Py 3.10. On Windows, pip skips the extra, so name `milvus-lite` explicitly ([docs](https://milvus.io/docs/milvus_lite.md)) | In-process, via `MilvusClient("./x.db")`. Only one process may own the directory | PyMilvus `MilvusClient` API (same as Milvus server) | Yes: BM25 schema function, plus hybrid with `RRFRanker` / `WeightedRanker` ([README](https://raw.githubusercontent.com/milvus-io/milvus-lite/main/README.md)) | Apache-2.0 (PyPI) |
| **pgvector** | Needs PostgreSQL 15+. macOS: `make install` (may need sudo), Homebrew, or bundled in Postgres.app. Windows: Visual Studio C++, then `nmake` from an **admin** prompt. conda-forge or Docker are the alternatives ([README](https://github.com/pgvector/pgvector)) | Yes / Yes, but not no-admin on Windows unless via conda-forge (**unconfirmed** that this avoids admin) | Postgres server on a TCP port | SQL (`ORDER BY embedding <-> $1`) | Yes, with Postgres FTS (`tsvector` / `ts_rank_cd`) plus RRF in SQL (README) | PostgreSQL Licence ([LICENSE](https://raw.githubusercontent.com/pgvector/pgvector/master/LICENSE)) |
| **Weaviate Embedded** | Built into the Python client (`weaviate.connect_to_embedded()`). It downloads the Weaviate server binary on first run | **Linux and macOS only. No Windows** ([embedded](https://docs.weaviate.io/deploy/installation-guides/embedded)) | Child server process tied to the client: HTTP :8079, gRPC :50060 | Weaviate client (gRPC/REST) | Yes, Weaviate hybrid (BM25 + vector) | Status: **experimental**. Licence: BSD-3-Clause, except the `wl/` directory, which is enterprise-licensed ([LICENSE](https://raw.githubusercontent.com/weaviate/weaviate/main/LICENSE)) |
| **sqlite-vec** | `pip install sqlite-vec` 0.1.9 stable (0.1.10a4 pre-release): win x64 wheel 292.8 kB, macOS arm64 165 kB, macOS x64 131 kB ([PyPI](https://pypi.org/project/sqlite-vec/)) | Yes / Yes | In-process SQLite extension (`sqlite3` + `load_extension`) | SQL `vec0` virtual table, `WHERE embedding MATCH ? ORDER BY distance` | No built-in hybrid. You combine it with SQLite FTS5 and fuse in SQL or code; the docs do not cover this (**unconfirmed**) | MIT / Apache-2.0. The docs call themselves pre-v1 and "work-in-progress" ([site](https://alexgarcia.xyz/sqlite-vec/)) |

What this means for this app:
- These stores are fully in-process with Windows + macOS wheels: **LanceDB**, **Chroma**, **sqlite-vec**, **Milvus Lite** (Windows is only lightly tested) and **qdrant-client local**.
- **Qdrant's binary** is the one real server that needs no install or admin step.
- **Weaviate Embedded** has no Windows support, and **pgvector** needs a Postgres install.
- **Python's `sqlite3` loading extensions:** some macOS system/python.org builds disable `enable_load_extension`. This is **unconfirmed** for current builds; test it on the target interpreter.

### (b) Hosted vector stores

| Service | Auth | Upsert | Query | Server-side embedding | Hybrid | HIPAA BAA |
|---|---|---|---|---|---|---|
| **Pinecone** | `Api-Key: <key>` header, plus `X-Pinecone-Api-Version: 2026-10` ([auth](https://docs.pinecone.io/reference/api/authentication)) | Documents API (index host): `POST /namespaces/{ns}/documents/upsert` ([upsert](https://docs.pinecone.io/guides/index-data/upsert-data)). Vector indexes use `/vectors/*`; legacy integrated indexes use `/records/*` | `POST /namespaces/{ns}/documents/search` ([ref](https://docs.pinecone.io/reference/api/2026-10/data-plane/search_documents)) | Yes, "integrated embedding" (`embed` on a string field): llama-text-embed-v2, multilingual-e5-large, text-embedding-3-small/large, gemini-embedding-2, plus pinecone-sparse-english-v0 ([models](https://docs.pinecone.io/models/overview)) | Yes: full-text BM25 field + dense in one request, or client-side RRF ([hybrid](https://docs.pinecone.io/guides/search/hybrid-search)) | HIPAA on **Standard** ($190/mo add-on) and **Enterprise** (included). Not on Starter/Builder ([pricing](https://www.pinecone.io/pricing/)) |
| **Azure AI Search** (now titled "Foundry IQ (Azure AI Search)") | `api-key: <admin/query key>` header, or Entra ID `Authorization: Bearer` ([keys](https://learn.microsoft.com/en-us/azure/search/search-security-api-keys)) | `POST /indexes/{i}/docs/index?api-version=2026-10-01` (**unconfirmed** on the page read; api-version is from the keys page) | `POST /indexes/{i}/docs/search?api-version=...` with `vectorQueries` (**unconfirmed** path, same caveat) | Yes, integrated vectorization. Index time: AzureOpenAIEmbedding / AML / Vision / Custom Web API skills. Query time: matching **vectorizers** ([IV](https://learn.microsoft.com/en-us/azure/search/vector-search-integrated-vectorization)) | Yes: text + vector merged by RRF ([quickstart](https://learn.microsoft.com/en-us/azure/search/search-get-started-vector)) | BAA included by default via Microsoft Product Terms/DPA for in-scope services ([HIPAA](https://learn.microsoft.com/en-us/azure/compliance/offerings/offering-hipaa-us)). Per-service scope is on the "Cloud services in audit scope" list (AI Search not checked) |
| **AWS Bedrock Knowledge Bases** | SigV4 (`bedrock-agent` / `bedrock-agent-runtime`) | `PUT /knowledgebases/{kb}/datasources/{ds}/documents` (IngestKnowledgeBaseDocuments, max 10 docs) ([ref](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_agent_IngestKnowledgeBaseDocuments.html)) | `POST /knowledgebases/{kb}/retrieve` ([ref](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_agent-runtime_Retrieve.html)) | Yes, always: Titan Text Embeddings V2 (256/512/1024), Titan G1, Cohere Embed v3 ([models](https://docs.aws.amazon.com/bedrock/latest/userguide/knowledge-base-supported.html)) | `overrideSearchType: HYBRID`, **only** on RDS, OpenSearch Serverless and MongoDB stores with a filterable text field; other stores fall back to semantic ([config](https://docs.aws.amazon.com/bedrock/latest/userguide/kb-test-config.html)) | "Amazon Bedrock" is HIPAA-eligible under the AWS BAA ([list](https://aws.amazon.com/compliance/hipaa-eligible-services-reference/)) |
| ↳ **S3 Vectors** | SigV4 (`s3vectors`) | `POST /PutVectors` (≤500 vectors) ([ref](https://docs.aws.amazon.com/AmazonS3/latest/API/API_S3VectorBuckets_PutVectors.html)) | `POST /QueryVectors` ([ref](https://docs.aws.amazon.com/AmazonS3/latest/API/API_S3VectorBuckets_QueryVectors.html)) | No (bring vectors) | Yes, directly: `queryVector` + `queryTexts` gives BM25 + RRF, on an index in `ENHANCED` mode. KB's own HYBRID list does not include S3 Vectors | "Amazon S3" is listed; S3 Vectors is not named (**unconfirmed**) |
| ↳ **OpenSearch Serverless** | SigV4 (service `aoss`) | `POST {index}/_doc`, `PUT {index}/_doc/{id}` ([guide](https://docs.aws.amazon.com/opensearch-service/latest/developerguide/serverless-vector-search.html)) | `GET/POST {index}/_search` with a `knn` query | No (bring vectors). Neural plugin on Serverless is **unconfirmed** | Full-text + k-NN in the same index (guide); hybrid via KB | "Amazon OpenSearch Service" is listed; Serverless is not named separately (**unconfirmed**) |
| **Google Vertex AI Vector Search** (docs now under "Gemini Enterprise Agent Platform") | `Authorization: Bearer <OAuth token>` | `POST https://{loc}-aiplatform.googleapis.com/v1/projects/{p}/locations/{loc}/indexes/{id}:upsertDatapoints` ([update](https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/vector-search/update-rebuild-index.md.txt)) | `POST https://{public-endpoint-domain}/v1/projects/{p}/locations/{loc}/indexEndpoints/{id}:findNeighbors` ([query](https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/vector-search/query-index-public-endpoint.md.txt)) | Dense via the platform Embedding API (≤768-d per the hybrid page). Sparse embeddings are yours to make | Yes: dense + sparse per datapoint, RRF with `rrf_ranking_alpha` ([hybrid](https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/vector-search/about-hybrid-search.md.txt)) | Google Cloud BAA via account manager ([HIPAA](https://cloud.google.com/security/compliance/hipaa-compliance)). "Gemini Enterprise Agent Platform" is on the covered list ([covered](https://cloud.google.com/security/compliance/hipaa)) |
| **Google Vertex AI Search** (now "Agent Search", Discovery Engine) | Bearer OAuth | `POST /v1beta/{parent=.../dataStores/*/branches/*}/documents:import`. v1 path **unconfirmed** ([REST](https://docs.cloud.google.com/generative-ai-app-builder/docs/reference/rest)) | `POST https://discoveryengine.googleapis.com/v1/{servingConfig=.../servingConfigs/*}:search` ([ref](https://docs.cloud.google.com/generative-ai-app-builder/docs/reference/rest/v1/projects.locations.collections.dataStores.servingConfigs/search)) | Yes, fully managed parse/chunk/embed | Managed search. Keyword + semantic blend is assumed, not checked (**unconfirmed**) | "Agent Search on Gemini Enterprise Agent Platform" is on the covered list ([covered](https://cloud.google.com/security/compliance/hipaa)) |
| **OpenAI vector stores** | `Authorization: Bearer <key>` | Upload with `POST /v1/files`, then `POST /v1/vector_stores/{id}/files` (`file_id`, `chunking_strategy`, `attributes`) or `/file_batches` ([ref](https://developers.openai.com/api/reference/resources/vector_stores)) | `POST /v1/vector_stores/{id}/search` (`query`, `filters`, `max_num_results` ≤50, `ranking_options`, `rewrite_query`) | Yes. Default chunking is 800 tokens with 400 overlap; the model used is not stated ([retrieval](https://developers.openai.com/api/docs/guides/retrieval)) | Yes: `ranking_options.hybrid_search` {`embedding_weight`, `text_weight`} via RRF | BAA: `/v1/vector_stores`, `/v1/files` and `/v1/embeddings` are HIPAA-eligible with an executed BAA + Modified Retention ([HIPAA](https://help.openai.com/en/articles/20001069-hipaa-eligible-products-and-functionality)). Vector stores are **not** ZDR-eligible |
| **Weaviate Cloud** | `Authorization: Bearer <API key>`, plus provider-key headers such as `X-Cohere-Api-Key` ([connect](https://docs.weaviate.io/weaviate/connections/connect-cloud)) | `POST /v1/batch/objects` ([REST](https://docs.weaviate.io/weaviate/api/rest)) | `POST /v1/graphql`, or REST `POST /v1/search/{collection}/hybrid` (REST page), or gRPC | Yes, **Weaviate Embeddings** (snowflake-arctic-embed-m-v1.5 / -l-v2.0, colmodernvbert) plus third-party vectorizer modules ([embeddings](https://docs.weaviate.io/cloud/embeddings)) | Yes (BM25 + vector) | HIPAA only on the **Dedicated** plan, AWS ([pricing](https://weaviate.io/pricing)) |
| **Qdrant Cloud** | `api-key: <key>` header, or `Authorization: Bearer <key>` ([auth](https://qdrant.tech/documentation/cloud/authentication/)) | `PUT /collections/{c}/points` (standard Qdrant; not re-checked on this pass: **unconfirmed**) | `POST /collections/{c}/points/query` ([hybrid](https://qdrant.tech/documentation/concepts/hybrid-queries/)) | Yes, **Cloud Inference**: multilingual-e5-small, mxbai-embed-large-v1, all-minilm-l6-v2, splade_pp, `qdrant/bm25`, colbert; plus proxied OpenAI/Cohere/Jina ([inference](https://qdrant.tech/documentation/cloud/inference/)) | Yes (prefetch + RRF/DBSF) | BAA "available for Qdrant Managed Cloud", contact sales ([security](https://qdrant.tech/documentation/cloud-security/)) |
| **Elastic Cloud** | `Authorization: ApiKey <key>` ([semantic_text](https://www.elastic.co/docs/solutions/search/semantic-search/semantic-search-semantic-text)) | `POST /{index}/_doc` or `_bulk` (standard ES; **unconfirmed** on this pass) | `POST /{index}/_search` (`match` on a `semantic_text` field) | Yes, `semantic_text` + inference endpoints. Default on 9.4+/Serverless is `.jina-embeddings-v5-text-small` (EIS); also `.elser-2-elastic`, e5 | Yes: semantic_text + lexical `text` field (separate hybrid page; RRF retriever not re-read) | Security page: "all Elastic Cloud subscription tiers" on AWS/Azure/GCP allow a HIPAA BAA ([security](https://www.elastic.co/cloud/security)). Older feature matrices tie it to Platinum/Enterprise; confirm with sales |

### (c) Embedding models and APIs

#### Local

| Option | Endpoint | OpenAI shape? | Dimensions | Auth |
|---|---|---|---|---|
| **Ollama** | `POST http://localhost:11434/v1/embeddings` ([compat](https://docs.ollama.com/api/openai-compatibility)) | Yes: `model`, `input` (string or array), `encoding_format`, `dimensions`. Token arrays and `user` are not supported | Model sizes are below | None locally. `https://ollama.com/v1` needs an API key |
| ↳ `nomic-embed-text` (v1.5) | (as above) | | **768**. Matryoshka down to 64. Needs `search_document:` / `search_query:` prefixes. 274 MB, 2K ctx ([ollama](https://ollama.com/library/nomic-embed-text), [HF](https://huggingface.co/nomic-ai/nomic-embed-text-v1.5)) | |
| ↳ `mxbai-embed-large` | | | **1024** ([per Qdrant's model list](https://qdrant.tech/documentation/cloud/inference/)). 670 MB, **512 ctx**. Query prefix "Represent this sentence for searching relevant passages:" ([ollama](https://ollama.com/library/mxbai-embed-large), [HF](https://huggingface.co/mixedbread-ai/mxbai-embed-large-v1)) | |
| ↳ `bge-m3` | | | **1024** dense, 8K ctx, 1.2 GB. The model also does sparse/ColBERT, but Ollama returns dense only (**unconfirmed**) ([ollama](https://ollama.com/library/bge-m3), [HF](https://huggingface.co/BAAI/bge-m3)) | |
| **LM Studio** | `POST http://localhost:1234/v1/embeddings` ([compat](https://lmstudio.ai/docs/developer/openai-compat)) | Yes | Per loaded model | Off by default. Optional `Authorization: Bearer` token ([auth](https://lmstudio.ai/docs/developer/core/authentication)) |
| **llama.cpp `llama-server`** | `/v1/embeddings` when started with `--embedding`; `--pooling` mean/cls/last/... ([README](https://raw.githubusercontent.com/ggml-org/llama.cpp/master/tools/server/README.md)) | Yes. The non-OAI `/embedding` route has a different response shape | Per GGUF model | Optional `--api-key` / `--api-key-file` (Bearer). The README read gives the default port as 9931 (verify). The README does not mention prebuilt Win/macOS binaries (**unconfirmed**) |
| **HF TEI** | `POST http://localhost:8080/v1/embeddings` (also native `/embed`) ([quick tour](https://huggingface.co/docs/text-embeddings-inference/quick_tour)) | Yes | Per model | None by default. **No-Docker path is `cargo install` from source** (Rust; `-F metal` on Apple silicon, `-F mkl` on x86) ([local CPU](https://huggingface.co/docs/text-embeddings-inference/local_cpu)). Windows is not documented (**unconfirmed**) |

#### Hosted

| Option | Endpoint | OpenAI shape? | Dimensions | Auth | BAA / HIPAA |
|---|---|---|---|---|---|
| **OpenAI** text-embedding-3-small / -large | `POST https://api.openai.com/v1/embeddings` ([guide](https://developers.openai.com/api/docs/guides/embeddings)) | Yes (native) | 1536 / 3072 default, shortened with `dimensions`. 8192 tokens per input | `Authorization: Bearer` | `/v1/embeddings` is HIPAA-eligible with a BAA (+ Modified Retention) and is ZDR-eligible ([HIPAA](https://help.openai.com/en/articles/20001069-hipaa-eligible-products-and-functionality)) |
| **Voyage** voyage-4 / -4-large / -4-lite / code-4; voyage-3.5 / -3.5-lite (older) | `POST https://api.voyageai.com/v1/embeddings` ([docs](https://docs.voyageai.com/docs/embeddings)) | Similar (`input`, `model`) plus Voyage-only `input_type`, `output_dimension`. The docs do not claim OpenAI compatibility | 1024 default; 256/512/1024/2048. 32K ctx | `Authorization: Bearer` | A BAA is built into the Terms of Service and applies when the customer is a covered entity or business associate ([ToS](https://www.voyageai.com/tos)) |
| **Cohere** embed-v4.0 (also embed-v5.0-pro / -fast) | Native `POST https://api.cohere.com/v2/embed` ([ref](https://docs.cohere.com/reference/embed)). Compat: `https://api.cohere.ai/compatibility/v1` → `/embeddings` ([compat](https://docs.cohere.com/docs/compatibility-api)) | Native: no (`input_type` required). Compat: yes (`input`, `model`, `encoding_format` float/base64). The compat page's example uses embed-v5.0-pro; embed-v4.0 via compat is **unconfirmed** | v4: 256/512/1024/**1536**; v5: up to **2048**. 128K ctx ([models](https://docs.cohere.com/docs/cohere-embed)) | `Authorization: Bearer` | BAA only for **custom-model engagements**, not hosted SaaS ([trust center](https://cohere.com/blog/hipaa-business-associate-agreements-for-custom-model-development)) |
| **Azure OpenAI** | `POST https://{resource}.openai.azure.com/openai/v1/embeddings`, `model` = deployment name ([how-to](https://learn.microsoft.com/en-us/azure/ai-foundry/openai/how-to/embeddings)) | Yes (plain `openai` SDK with `base_url`) | As OpenAI. 8192 tokens per input, ≤2048 inputs, 300K tokens per request | Entra `Authorization: Bearer` (scope `https://ai.azure.com/.default`) or API key (`api-key` header, **unconfirmed** on this page) | Microsoft BAA by default via Product Terms ([HIPAA](https://learn.microsoft.com/en-us/azure/compliance/offerings/offering-hipaa-us)) |
| **AWS Bedrock Titan Text Embeddings V2** (`amazon.titan-embed-text-v2:0`) | `bedrock-runtime` InvokeModel `POST /model/{id}/invoke`, body `{inputText, dimensions, normalize}` ([card](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-amazon-titan-text-embeddings-v2.html)) | **No.** The model card lists Invoke only: no Chat Completions or Responses, no bedrock-mantle. Bedrock's OpenAI-compatible docs cover chat/responses/models, not `/embeddings` ([OAI compat](https://docs.aws.amazon.com/bedrock/latest/userguide/inference-chat-completions.html)) | 1024 (default) / 512 / 256. 8192 tokens ([Titan](https://docs.aws.amazon.com/bedrock/latest/userguide/titan-embedding-models.html)) | SigV4, or Bedrock API key (`AWS_BEARER_TOKEN_BEDROCK`, Bearer) | Bedrock is HIPAA-eligible under the AWS BAA ([list](https://aws.amazon.com/compliance/hipaa-eligible-services-reference/)) |
| **Gemini API** gemini-embedding-001 (text) / gemini-embedding-2 (multimodal) | Native `POST https://generativelanguage.googleapis.com/v1beta/models/{m}:embedContent` ([docs](https://aistudio.google.com/docs/embeddings)). **Compat: `.../v1beta/openai/embeddings` is served** ([compat](https://aistudio.google.com/docs/openai)) | Native: no. Compat: yes | 3072 default, 128–3072 via `output_dimensionality`. 001: 2,048 tokens; 2: 8,192 tokens. 001 needs manual normalisation below 3072. 2 takes no `task_type` | `x-goog-api-key` (native); Bearer API key (compat) | Gemini API (AI Studio) BAA is **not stated**. For HIPAA, use the Vertex / "Gemini Enterprise Agent Platform" route, which is on the Google Cloud BAA list ([covered](https://cloud.google.com/security/compliance/hipaa)) |
| **LiteLLM proxy** | `POST http://{proxy}:4000/v1/embeddings` (also `/embeddings`) ([docs](https://docs.litellm.ai/docs/embedding/supported_embedding)) | Yes, and it translates for Bedrock Titan, Vertex, Cohere, Voyage, Gemini, Mistral, HF and OpenAI-compatible servers | Per upstream model | `Authorization: Bearer <master or virtual key>` | Inherits upstream; self-hosted |

#### Takeaways
- **One request shape covers most of the list:** `POST {base}/v1/embeddings` with `{model, input[, dimensions]}` works for OpenAI, Azure (`/openai/v1`), Gemini compat, Cohere compat, Ollama, LM Studio, llama.cpp, TEI and LiteLLM.
- **Titan V2** (Invoke only) and Voyage's or Cohere's native APIs need their own adapters. LiteLLM is the alternative.
- **Dimensions are fixed at index creation**, so store `(provider, model, dims)` with each collection and re-embed on change. For example, the Gemini 001 and 2 embedding spaces are incompatible.
- **Query/document prefixes are part of the model contract:** nomic needs `search_query:` / `search_document:` and mxbai needs its query prompt. Voyage and Cohere express this as `input_type`.

## What was built

- `taskuary/kbstores.py`: the store choice, the six store roads (LanceDB, Qdrant, Pinecone - vectors and integrated embedding -,
  Azure AI Search, Elasticsearch and Weaviate, the last three making their own index or collection), `sync` (the mirror, by the `kb_sync` ledger), `hybrid` (the one search), `status`,
  `choices` and `test` for the card.
- `taskuary/kbembed.py`: `road` - the embedder is the server at an address or an AI card of his, on its own address and key;
  answers that are not 200 said with the way on. The Bedrock card embeds with Titan Text Embeddings on InvokeModel (its OpenAI
  surface has no `/embeddings`), its API key the bearer, one passage a call.
- `taskuary/store.py`: the `kb_sync` table and its five methods; the `kb_embed_card` setting (schema, defaults).
- `taskuary/knowledge.py` (the narrowest touch): reindex calls `kbstores.sync` after the backfill; `search` goes through
  `kbstores.hybrid` and takes `said`; the card's Test and status carry the store's lines. `_hybrid` moved to kbstores.
- `taskuary/agenttools.py`: `search_knowledge` says what could not be searched (done / not done / next); description unchanged.
- `taskuary/deps.py`: `lancedb` is an optional package; a card's packages may depend on its config (the knowledge card's store).
- `taskuary/server.py`: `GET /api/knowledge/vectors` (the card's store and embedder and what it can pick); the search box's answer
  carries `said`.
- The card (`website/src/ConnectorsView.jsx`, `KbVectors`): Vector store and Embedder pickers, each store's fields, LanceDB's
  install state with Install now, Pinecone's integrated-embedding switch, and one line of what is sent where.
- Catalogue: `connectorcatalog.json` (the card's words, its match words, `store_key` declared secret), `website/src/logos.jsx`,
  `docs/site/connections.md`; `pyproject.toml` (`vectors` extra; `lancedb` in `dev` so CI runs the local store for real).
- `tests/test_kbstores.py`: upsert then query returns the passage, and the card's Test reads it, on Qdrant, Pinecone, Azure AI
  Search, Elasticsearch and Weaviate (HTTP stubbed at
  `requests.request`) and on LanceDB for real; only what changed is sent, what was dropped is deleted; switching the embedder
  re-embeds and re-sends into the new model's collection; a key turned away is said with the way on, the search still answers from
  the vectors here and the agent's tool says not done / next; a store that embeds server side is sent text and no embedder runs;
  nothing leaves for a provider he did not pick (every host recorded); the AI-card embedder roads (OpenAI, Azure OpenAI, the HIPAA
  AI gateway, Ollama) and the refusals (no embeddings, no key, card gone); the card's LanceDB install in the background.

## What is left

- **More stores**, each one more class in `kbstores.ROADS`: Chroma (embedded; its own wheel is ~23 MB but a clean install of it
  here, 2026-12-13, pulled 87 packages and ~390 MB - heavier than LanceDB, with more to conflict in `~/.taskuary/packages`, so not added), Milvus Lite (Windows lightly tested), sqlite-vec (pre-v1), OpenAI vector stores
  (file-based: Taskuary would upload files, not passages - a different shape), AWS (S3 Vectors / Bedrock Knowledge Bases, SigV4 through
  the AWS card's boto3), Vertex AI Vector Search (the Google Cloud card's token).
- **Pinecone's Documents API** (`/namespaces/{ns}/documents/*`, API version 2026-10) is the newest surface; this build pins
  `2025-04` and the `/vectors` and `/records` calls, which the research shows still documented.
- **Embedders that are not OpenAI-shaped**: Voyage and Cohere's native APIs (`input_type`), and model prompts (nomic's `search_query:` / `search_document:` prefixes) - today a
  model is sent the passage as it reads.
- **A Qdrant binary Taskuary runs itself** (the runner-up local store): fetch, checksum-pin and supervise it like the browser
  (`browserruntime.py`) - for an owner who wants a server other tools can also reach.
- **Several Knowledge base cards with different embedders**: the embedder is one setting for the app; per-card embedders would need the
  query vector per card.
- **The old data in a store he moved away from** stays there (the ledger forgets it); a "clear it there" press is not built.

## How to try it on the demo world

The demo world shows the card and every choice, but its connections are fixed (the demo refuses a save to a card, with a 403 in the
page), so the pick does not stay there. To run it end to end, start a scratch install the same way - its own home, nothing of yours:
`TASKUARY_HOME=<an empty folder> taskuary` - and follow the same steps.

1. `taskuary --demo` (to look) or the scratch install (to run it), then Connections -> Files & sheets -> Knowledge base.
2. Make a folder with two invented documents - e.g. `leave.md` ("Leave of absence is granted for up to twelve weeks.") and
   `parking.md` ("Parking permits come from the front desk.") - and put its path in *Folders on this machine*.
3. *Search by meaning*: Vector store **LanceDB** - the line under it says it is being installed (or press Install now); Embedder
   **A server at an address** with Ollama running (`ollama pull nomic-embed-text`), or **Your OpenAI card** with model
   `text-embedding-3-small` if the demo has a keyed one.
4. Turn the card on, press **Test** (it names the embedder, its dimensions and LanceDB's folder), then **Reindex now** - it says how many
   passages were sent.
5. Ask the card's search box "how much time off do I get" - the leave policy comes back with no word in common. Pick **Pinecone** or
   **Azure AI Search** with a test key to see a refused key said on the card's Test and in the search.
