# Talk to Taskuary in Slack or Teams

Use a private chat to ask a question, review a draft or continue a walkthrough from the desktop. The bots use the same Assistant conversation and approval checks as WhatsApp and Telegram. Your existing workplace inbox connections stay separate.

**The user ID you enter gets your assistant's access.** Check it against your own profile before enabling the bot. Other users, groups and channels are ignored by the bot. Workspace administrators may control installation and retention. Messages and displayed task details pass through the chat provider.

Keep Taskuary running and online. Both integrations open outbound sockets. No public URL is required. This version handles text and buttons. Use the desktop for file transfers and voice input.

## Slack

1. [Create a Slack app](https://api.slack.com/apps) for your workspace. Use a dedicated bot. Enable [Socket Mode](https://docs.slack.dev/apis/events-api/using-socket-mode/) and create an app-level token with `connections:write`.
2. Give the bot `im:history`, `chat:write` and `commands`. Subscribe to the bot event `message.im`, enable interactivity and create the slash command `/taskuary`. In App Home, enable the Messages tab and allow users to send messages. Install or reinstall the app.
3. Open **New → Connections → Slack assistant bot**. Copy your workspace ID from the T… segment of the Slack web app URL. Use **Copy member ID** on your own Slack profile. Paste the app-level token (`xapp-`) and bot token (`xoxb-`) from the same app into their respective fields.
4. Select **Test** and switch the bot on. Send **Walk me through my tasks** in the bot DM first. Once paired, use `/taskuary menu`, `/taskuary next`, `/taskuary back` and `/taskuary pause` in that DM.

## Microsoft Teams

1. Create a new bot in [Teams Developer Portal](https://dev.teams.microsoft.com/) with a single-tenant Microsoft Entra app registration. [Select Socket Mode](https://learn.microsoft.com/en-us/microsoftteams/platform/agents-in-teams/configure-delivery-methods-for-agents). Microsoft currently limits this preview to new registrations. Your organization may need to enable custom apps.
2. Add the bot to a Teams app with **Personal** scope and install it for yourself.
3. In **New → Connections → Teams assistant bot**, enter the directory (tenant) ID and application (client) ID from the registration. Copy your own **Object ID** from **Entra → Users**. The application's object ID identifies the app, so it cannot verify your messages.
4. Enter the client secret **value**, select **Test** and switch on. Send `/menu` in a one-to-one chat with the bot. Use the buttons or type `/next`, `/back` or `/pause`.

## Verify the connection

**Test** requests socket credentials. To check delivery in both directions, send your first private message, then open **Settings → Phone & chats → Look again**. Check for **Private chat paired** and use **Send test message**. Verify the reply in your own chat.

New bots default to **Whenever I message it**. Choose **Only during a walkthrough** to require a desktop handoff, or **Off** to stop listening. You can switch the connection off entirely from its card.

If no reply arrives, check that the socket is connected and your user and workspace or tenant IDs match. Slack needs both tokens from the same app. Teams needs a Socket Mode registration and a personal installation. A second process using the same bot may receive the message instead.
