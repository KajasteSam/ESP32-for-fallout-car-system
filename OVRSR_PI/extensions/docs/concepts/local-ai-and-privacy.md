# Local AI and privacy boundaries

The assistant is designed for local execution because vehicle questions can involve private usage and operational data, and the project requires offline operation. Its provider protocols make it possible to connect local implementations without coupling the core pipeline to a particular model library.

The current assistant package contains no hosted API client and does not download providers or models at runtime. Test mocks provide deterministic behavior; they are not real AI. Only an optional `espeak-ng` adapter is provided for local speech output. Wake-word detection, STT, and LLM inference still need production implementations.

The boundary is architectural, not a technical sandbox. Any injected provider could perform network I/O unless its implementation is reviewed. The project owner must verify dependencies, model provenance, runtime network behavior, data retention, and hardware suitability before integration.

Vehicle measurements and maintenance records follow a separate path from general LLM responses. The assistant routes those questions to read-only providers, and missing, stale, invalid, or unsupported vehicle information becomes unverified. It does not ask the LLM to invent a replacement value.

See [the provider decision](../adr/ADR-0002-local-provider-boundary.md), [provider guide](../how-to/adding-local-provider.md), and [assistant overview](../OVERVIEW.md).
