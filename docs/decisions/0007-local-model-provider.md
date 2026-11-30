# Optional local-model provider and independent evidence checks

Status: accepted for checkpoint 5A.

Keep deterministic review as the default. A typed async provider contract supports deterministic, local-model and test-fixture implementations. Fixture output is labelled fixture/test-fixture and has no public submission mode. Existing CLI/API requests without provider fields remain deterministic; normalized deterministic idempotency identities remain compatible with prior rows.

Use the documented Ollama non-streaming chat API for the first local adapter. Every model request supplies an exact installed model tag, loopback origin, bounds, and an explicit caller confirmation that the runtime's cloud features are disabled. Read version/tags/show before generation, accept only supported local GGUF metadata, filter cloud/remote entries, reject redirects/encoded/oversized responses, and disable environment proxies. No download, model substitution, agent hook, runtime installation or global runtime configuration occurs. HTTPX2 was already locked for tests and is promoted to a runtime dependency for cancellation-aware HTTP.

Local-only confirmation and reported model metadata are not process attestation. CodeTrace cannot prevent an independently configured runtime/proxy from making network calls or changing a tag's weights between readiness and generation. The recorded digest is the readiness-reported digest, not a guarantee of pinned weights. The owner must run a trusted runtime with cloud features disabled.

Build byte-bounded, numbered changed-line excerpts from the captured backend snapshot, with small before-side windows and explicit skips/truncation. No whole-repository index is required. Prompt roles separate instructions from untrusted source data; no tools are offered. Prompt wording cannot guarantee resistance to instruction injection or correct conclusions.

Use a strict JSON schema and independent path/range/context/added-line validation. Invalid candidates fail the entire response; deduplicate validated suggestions. Permit one invalid-output retry using a fixed correction instruction, without echoing the bad answer. One total model deadline covers readiness and both attempts. Runtime/network/protocol errors do not trigger output retries or another provider. Cancellation closes CodeTrace's wait/connection; it does not attest that the runtime stopped computing.

Persist only provider configuration, safe job errors, validated finding text/locations, context counts, reported version/digest, attempts/latency and supplied final-attempt token counts. No full prompt/response/source snapshot is stored. Model finding text may still quote source; the history disclosure and deletion/retention controls apply. A valid location is not proof of a valid issue. Source attribution remains unknown.

Schema 4 uses additive columns only. The existing generic execution stage stays collecting/running/validating in storage; a nullable provider-stage column records waiting_for_model and the API exposes it as the effective stage. Completion/recovery clear that overlay. No history tables are rebuilt. Existing backup/transaction/foreign-key checks preserve jobs, retry links, ratings and keys.

5A provides API/CLI submission and compatible result readers. Provider selectors/readiness controls in both interfaces, installed-runtime compatibility, a real-model sample and manual quality judgment remain 5B. Stub/fixture tests establish transport/validation behavior only.

References checked: [Ollama chat](https://docs.ollama.com/api/chat), [installed models](https://docs.ollama.com/api/tags), [model metadata](https://docs.ollama.com/api-reference/show-model-details.md), [runtime version](https://docs.ollama.com/api-reference/get-version.md), [local-only runtime configuration](https://docs.ollama.com/faq), and [HTTPX2 async streaming](https://pydantic.dev/docs/httpx2/guides/async/).
