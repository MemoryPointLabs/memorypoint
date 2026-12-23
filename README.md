# <img src="https://memorypoint.dev/favicon.svg" width="32" height="32" alt=""> Memory Point

Long-term memory. Build and manage your knowledge to give AI agents the right context for each task.

Keep personal insights, project knowledge and team decisions in local files
you control. Choose where each entry applies, review changes and share
what matters with Codex CLI, Claude Code and other MCP clients.

```sh
uv tool install memorypoint
```

🧠 **Persistent memory** · 🔀 **Multi-agent** · 🔍 **Semantic search** · 🔒 **Local-first**

📜 **Source available** · Free for noncommercial use under [PolyForm Strict 1.0.0](https://polyformproject.org/licenses/strict/1.0.0).

[Quick start](#quick-start) · [12 use cases](https://github.com/MemoryPointLabs/memorypoint/blob/main/docs/use-cases/README.md) · [Team setup](https://github.com/MemoryPointLabs/memorypoint/blob/main/docs/team-setup.md) · [Documentation](https://github.com/MemoryPointLabs/memorypoint/blob/main/docs/REFERENCE.md)

## 🧠 One memory. Multiple AI agents.

Ever explained something to your AI agent, opened a new conversation and
had to explain it all over again?

```text
   Codex CLI       Claude Code       MCP clients
       │                │                 │
       └────────────────┼─────────────────┘
                        │
                   Memory Point
                        │
              Your project knowledge
                        │
         ┌──────────────┴──────────────┐
         │                             │
    Personal memory               Team memory
      Local files               Shared via Git
```

With the native plugins connected to the same project and store, fresh
Codex CLI and Claude Code sessions automatically receive active project-wide
rules. You can try this with both agents or just one.

## 💬 One question. Two versions of the rule.

[Connect your client](#quick-start) and open an empty folder outside your
existing projects. Keep the example in that folder.

### 1. Save a decision in Codex

> Save this rule in Memory Point for the current project only. Customers can
> request a refund within 45 days of delivery. We count from delivery because
> shipping times vary.

Review the rule, its scope and the destination. Approve it in your personal
`default` store.

### 2. Open Claude Code in a fresh conversation

Stay in the same folder on this computer. Leave the rule out of your question.

> A customer paid 50 days ago and received their order 40 days ago. Are
> they eligible for a refund under our current policy? Explain the deadline.

**Expected answer**

> Yes. The refund window is 45 days from delivery. The customer still has
> five days remaining.

### 3. Change your mind

> Our extended holiday return period has ended. Replace the refund rule in
> Memory Point with 30 days from delivery. Remember why we're changing it.

Approve the change. Ask the same question in another fresh conversation.

```text
                SAME QUESTION
                      │
         ┌────────────┴────────────┐
         │                         │
  Previous policy           Current policy
      45 days                  30 days
         │                         │
  🟢 Eligible               🔴 Too late
    5 days left              10 days late
```

The current rule is available to your connected agents. The previous version
remains in history. Try asking one more question.

> What was our previous refund policy, when did it change, and why?

That's project memory you can inspect, update and reuse.

## Quick start

You need Python 3.11+, [uv](https://docs.astral.sh/uv/getting-started/installation/)
and one AI client. The native integrations target Linux. Personal use
requires no Git repository or Memory Point account.

### Install Memory Point

```sh
uv tool install memorypoint
```

The installer also downloads [memorypoint-embeddings](https://pypi.org/project/memorypoint-embeddings/),
an approximately 80 MiB multilingual model and tokenizer. Search runs
locally after installation. See the [installation guide](https://github.com/MemoryPointLabs/memorypoint/blob/main/docs/installation.md)
for pip, desktop requirements and moving an existing store.

### Connect your AI agents

| Client | Setup |
| --- | --- |
| [Codex CLI](https://developers.openai.com/codex/cli/) | `memorypoint install codex` |
| [Claude Code](https://code.claude.com/docs/en/quickstart) | `memorypoint install claude-code` |
| Gemini CLI | [Manual MCP configuration](https://geminicli.com/docs/tools/mcp-server/) |
| GitHub Copilot in VS Code | [Manual MCP configuration](https://code.visualstudio.com/docs/agent-customization/mcp-servers) |
| Other compatible MCP clients | [Standard MCP server](https://github.com/MemoryPointLabs/memorypoint/blob/main/docs/installation.md#other-mcp-clients) |

In Codex, review and trust the Memory Point hooks in `/hooks`. Start a fresh
session after connecting your client. Try the refund example above.

For manual setup, run `memorypoint mcp serve` through your client and have
the agent request project context with `get_context`. By default, Memory Point
asks you to confirm changes in a desktop window. After three minutes of
inactivity, or immediately if the desktop is unavailable, Memory Point asks
through an [MCP confirmation form](https://github.com/MemoryPointLabs/memorypoint/blob/main/docs/installation.md#confirmation)
in your client. You have five minutes to answer the form.

### See what your agent can access

Run this from the project folder to inspect the context for a new session.

```sh
memorypoint get_context
```

To see which rules apply to a specific file, use a path in your project.

```sh
memorypoint get_context src/billing/refunds.py
```

On a desktop, run `memorypoint` to [browse records and their history](https://github.com/MemoryPointLabs/memorypoint/blob/main/docs/everyday-use.md#open-the-project-editor) without opening a chat.

[Installation guide](https://github.com/MemoryPointLabs/memorypoint/blob/main/docs/installation.md) · [Troubleshooting](https://github.com/MemoryPointLabs/memorypoint/blob/main/docs/installation.md#troubleshooting)

## 🔍 Was that a proposal or a decision?

Your original product specification says every customer must sign in before
checkout. Two weeks later, the team approves a different approach.

```text
📄 Original specification
   Require sign-in for every customer.

✅ Approved project rules
   apps/
   ├── retail/       Guest checkout allowed
   └── wholesale/    Sign-in required
```

[Connect your existing documentation](https://github.com/MemoryPointLabs/memorypoint/blob/main/docs/everyday-use.md#find-the-source)
and save the approved rules for their respective folders. Ask your agent
to check both.

> Should both applications require sign-in? Check the approved rules for
> each folder and quote the original specification.

Memory Point combines multilingual semantic search, source references and
confirmed knowledge. Your agent can find the original wording, identify
the current decision and determine where it applies.

[Explore document search and knowledge scopes →](https://github.com/MemoryPointLabs/memorypoint/blob/main/docs/everyday-use.md) · [Archive extraction (experimental)](https://github.com/MemoryPointLabs/memorypoint/blob/main/docs/REFERENCE.md#archive-extraction)

## 🤝 Commit your knowledge alongside your code

Your team already shares source code through Git. What about the knowledge
behind it?

```text
your-project/
├── src/                   Implementation
├── docs/                  Documentation
└── .memorypoint/
    ├── settings.json
    └── records/
        ├── decision/      What we decided
        ├── rule/          What must happen
        ├── fact/          What we know
        ├── procedure/     How we do it
        └── risk/          What could go wrong
```

Personal records stay outside your repository. For a shared project, create
a team store. Save the original refund rule and its replacement there. Review
and commit both versions alongside your code.

Six months later, a new teammate pulls the repository, connects their AI
agent and asks a question.

> Our old customer emails promise 45 days. The website says 30. Did we
> introduce a bug or change the policy? Show me the decision history.

Even if the original developer has left the company, the recorded reasoning
is still there.

[Set up team memory →](https://github.com/MemoryPointLabs/memorypoint/blob/main/docs/team-setup.md)

## 🚀 Where Memory Point helps

| Who | What you can do |
| --- | --- |
| 👨‍💻 [Developers](https://github.com/MemoryPointLabs/memorypoint/blob/main/docs/use-cases/README.md#for-you) | Switch AI tools and return to old projects without repeating the same requirements. |
| 🤖 [AI agents](https://github.com/MemoryPointLabs/memorypoint/blob/main/docs/use-cases/README.md#for-agents) | Look up the API contract, constraints and approved exceptions for the files being changed. |
| 👥 [Teams](https://github.com/MemoryPointLabs/memorypoint/blob/main/docs/use-cases/README.md#for-teams) | Give new teammates the reasoning behind a code review on their first assignment. |
| 🏢 [Companies](https://github.com/MemoryPointLabs/memorypoint/blob/main/docs/use-cases/README.md#for-companies) | Trace changes to requirements and share standards across repositories as people change roles. |

[Discover 12 practical use cases →](https://github.com/MemoryPointLabs/memorypoint/blob/main/docs/use-cases/README.md)

## Already using `AGENTS.md` or `CLAUDE.md`?

Keep them. They're a great place for stable project instructions.
Memory Point helps when your knowledge evolves.

- 🕓 **History** — What requirement was in effect three months ago?
- 🎯 **Scope** — Which exception applies to this particular file?
- 🔗 **Relationships** — What other decisions might this change affect?
- ⚠️ **Validation** — Does this information conflict with existing knowledge?
- 📚 **Evidence** — Where did we originally discuss this requirement?
- ✅ **Confirmation** — What exactly is my agent proposing to remember?

## 🔐 Your knowledge belongs to you

- Store your knowledge in local files.
- Keep personal and shared records separate.
- Choose what to share through Git.
- Search and index documents locally.
- Keep your saved knowledge when switching AI providers.

Your AI client may send retrieved context to its model provider. File and
repository permissions determine access to the underlying records. Keep
secrets out of records and connected sources.

[Privacy and storage →](https://github.com/MemoryPointLabs/memorypoint/blob/main/docs/privacy.md)

## License

Memory Point is available under the [PolyForm Strict License 1.0.0](https://polyformproject.org/licenses/strict/1.0.0).
It permits noncommercial use. It does not grant permission to modify or
redistribute Memory Point or build derivative works. Commercial use requires
separate permission. The team examples above show how to share your own
project records.

## 📖 Documentation

[Installation](https://github.com/MemoryPointLabs/memorypoint/blob/main/docs/installation.md) · [Everyday usage](https://github.com/MemoryPointLabs/memorypoint/blob/main/docs/everyday-use.md) · [Team collaboration](https://github.com/MemoryPointLabs/memorypoint/blob/main/docs/team-setup.md) · [Organizations](https://github.com/MemoryPointLabs/memorypoint/blob/main/docs/organization.md) · [CLI & MCP reference](https://github.com/MemoryPointLabs/memorypoint/blob/main/docs/REFERENCE.md) · [Architecture](https://github.com/MemoryPointLabs/memorypoint/blob/main/docs/ARCHITECTURE.md) · [PyPI](https://pypi.org/project/memorypoint/) · [Releases](https://github.com/MemoryPointLabs/memorypoint/releases)

---

### AI agents are replaceable. Your knowledge isn't.

<!-- mcp-name: io.github.MemoryPointLabs/memorypoint -->
