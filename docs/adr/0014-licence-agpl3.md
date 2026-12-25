# ADR-0014: AGPL-3.0 licence

**Status:** Accepted  
**Date:** 2026-11-23

## Context

Jinn is open source. A licence must be chosen that allows public use while protecting the project from being used as a closed-source hosted service without contributing back.

## Decision

We will licence Jinn under the **GNU Affero General Public License v3.0 (AGPL-3.0)**.

## Reasons

- AGPL-3.0 requires anyone who runs a modified version of Jinn as a network service to publish their source code — this closes the "SaaS loophole" of GPL.
- Jinn runs locally on the user's machine (not as a service), so the AGPL requirement does not burden end users.
- The licence is well understood, OSI-approved, and compatible with the project's open-source goal.

## Trade-offs

AGPL-3.0 is incompatible with certain copyleft (such as GPLv2-only) and proprietary dependencies, though compatible with standard permissive licenses (MIT, BSD, Apache-2.0). Any new dependency must be checked for license compatibility before it is added. Commercial use requires the user to comply with AGPL terms (source disclosure for modified network services).
