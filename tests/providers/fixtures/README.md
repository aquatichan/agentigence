# Provider response fixtures

These bodies and headers are **synthetic**: they follow the response shapes in the providers' API references
(Anthropic Messages, OpenAI Responses, Ollama `/api/chat`), checked on 2026-12-07. They were not recorded from
live calls, because no API key was available when H07 was built. The live tests (`IH_LIVE=1`) check the same
fields against a real response; replace these files with redacted recordings after the first live run.
