# Taskuary launch brief

## Copy for the GitHub About field

Taskuary is a local-first AI work partner. Group email, chats and tickets into tasks, delegate work to agents and review drafts on your computer. Open source under GNU AGPLv3.

Keep the website set to [taskuary.com](https://taskuary.com/). Replace the topic `opne-source` with `open-source`. Check the public About panel after saving. These changes require repository settings access.

## Demo script

1. Open the [guided request](https://taskuary.com/demo/?demo=guided) in a fresh tab. Say “Ruth needs the August vendor spend before a review. What would you check before replying?”
2. Choose **Start demo agent**. Explain that this is a prepared example. Compare the total with the category breakdown and edit the reply.
3. Simulate approval and show the confirmation that no email was sent.
4. Open the [sample inbox](https://taskuary.com/demo/) on desktop. Find **Reconcile the August GL export** and inspect the four transfers. Ask which piece of evidence the viewer would want next.
5. For real work, point to [setup](https://taskuary.com/docs/) and [permissions](https://taskuary.com/docs/security). Real accounts require configuration. Hosted AI can receive task context and incur charges.

## Draft announcement

> Which requests in your inbox still need you? Taskuary brings email, chats and tickets into one work list on your computer. You can delegate a task to an agent and review its draft alongside the request.
>
> [Try a simulated approval](https://taskuary.com/demo/?demo=guided) with fictional data, or [explore the full sample inbox](https://taskuary.com/demo/). No account or AI key needed for the demo. Where did you hesitate before approving the reply? [Tell us in Discussions](https://github.com/ldbumble/taskuary/discussions) using fictional examples.

## What to check first

| Priority | Change | Effort | Verification |
| --- | --- | --- | --- |
| High | Give first-time visitors a choice of guided request or full inbox | Small | Open both links on mobile and desktop. Only the guided link should offer **Start demo agent**. |
| High | Make local setup and data sharing clear | Small | Follow the README in a clean environment. Check the wheel description and links before publishing. |
| High | Correct the About text and topic above | Small, maintainer | Compare the public listing with the proposed text. |
| Medium | Keep search links current | Small | Rebuild docs. After deployment check the sitemap, canonical URLs and the sitemap line in the managed robots response. |
| Medium | Offer one scoped first issue | Medium, maintainer | Reproduce a real problem, list the files and acceptance test, then apply the label. Check the [open starter list](https://github.com/ldbumble/taskuary/labels/good%20first%20issue). |

Before sharing, verify [the latest release](https://github.com/ldbumble/taskuary/releases/latest) includes the installer and matches [PyPI](https://pypi.org/project/taskuary/). After launch, compare weekly GitHub referral traffic, setup questions and first-time PRs with the preceding week. Record counts separately. Package downloads do not establish active use.
