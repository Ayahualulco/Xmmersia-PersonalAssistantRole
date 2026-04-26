# Xmmersia-PersonalAssistantRole

**RoleCore** — the Role abstraction for Xmmersia agents.

Part of the [Xmmersia](https://github.com/Ayahualulco) ecosystem — bringing education to everyone, leaving no one behind.

---

## What is a Role?

Xmmersia has two foundational Core libraries: **AgentCore** defines what an agent *is* (identity, awakening, skills), and **HubCore** defines where an agent *meets humans* (presentation, auth, skill exposure). Between them sits a question neither answers: **what does an agent actually do, and for whom?**

A **Role** answers that question. It bundles a set of skills, a knowledge schema, a storage adapter, a binding to a specific human, and a hub contract — into a reusable module any agent can adopt.

This repo ships **`PersonalAssistantRole`** as its first concrete role: the pattern Diana uses to serve Jennifer Jones, formalized so any future Mate (starting with Gaston, for Marc) can adopt it.

## Status

🏗️ **Phase 1 — under construction.** This README will be expanded as the library takes shape.

## License

MIT — see [LICENSE](./LICENSE).
