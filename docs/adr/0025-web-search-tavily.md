# ADR-0025: Tavily as the default SearchProvider

**Status:** Accepted  
**Date:** 2026-12-25

## Context

Jinn includes a built-in web search tool (`web_search`, M6) behind a pluggable `SearchProvider` interface (`docs/architecture/00-master.md` §1 & §3). It needs a default search backend that returns reliable agent-ready results cross-platform without requiring a credit card from end users.

## Decision

We will use **Tavily** as the default built-in `SearchProvider` implementation, using a user-supplied API key stored in the OS keychain and injected into the built-in search server only via spawn environment variables (`docs/architecture/00-master.md` §3 & §4 Rule 9).

## Reasons

- Offers a free tier with no credit card required, lowering setup friction for local desktop users (`docs/architecture/00-master.md` §3).
- Provides structured search snippets designed for LLM tool consumption without fragile HTML scraping of search engines.
- Sits cleanly behind `SearchProvider`, allowing Brave Search, Ollama web search, or other adapters to plug in without changing the agent loop or UI.

## Trade-offs

Requires the user to obtain and save a Tavily API key before `web_search` works (if no key is configured, web search stays off with clear guidance, per `docs/SCOPE.md` §6). Queries sent to `web_search` leave the machine and therefore always require explicit backend-enforced user approval (`docs/SCOPE.md` §8).
