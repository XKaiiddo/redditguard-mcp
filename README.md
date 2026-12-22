<div align="center">

<img src="assets/banner.svg" alt="RedditGuard MCP" width="100%"/>

# RedditGuard MCP

**The safe Reddit MCP server for AI agents.**
Research Reddit · Check the rules · Preview every post · Post only after the user says yes

[![Python](https://img.shields.io/badge/Python-3.9%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org)
[![MCP](https://img.shields.io/badge/MCP-Model_Context_Protocol-FF4500?style=for-the-badge)](https://modelcontextprotocol.io)
[![Tools](https://img.shields.io/badge/Tools-118-ffb347?style=for-the-badge)](#-47-tools)
[![Dependencies](https://img.shields.io/badge/Dependencies-Zero-2ea44f?style=for-the-badge)](#-quick-start)
[![License](https://img.shields.io/badge/License-MIT-blue?style=for-the-badge)](LICENSE)
[![GitHub stars](https://img.shields.io/github/stars/XKaiiddo/redditguard-mcp?style=for-the-badge&color=FF4500)](https://github.com/XKaiiddo/redditguard-mcp/stargazers)

[Quick Start](#-quick-start) · [118 Tools](#-47-tools) · [Safe Posting Flow](#-safe-posting-flow) · [What to tell your AI](docs/USAGE.md) · [Custom Agent](docs/CUSTOM-AGENT.md) · [Safety](#-built-in-safety)

</div>

---

## Why RedditGuard?

Most Reddit tools just post. **RedditGuard protects your account first** — because one spammy post on a young account can mean a permanent ban.

| Protection | How it works |
|---|---|
| 📜 **Rules check** | Reads the live rules of the community before every post |
| 🛡️ **Safety check** | Selling words, links, emoji titles, AI-style text, low karma, young account → risk score |
| 🇬🇧 **Easy English check** | Short sentences, simple words, English only |
| ✅ **Confirm gate** | Agent shows a preview to the user. No confirm code = no post. Enforced in code |
| 🚨 **High-risk block** | High risk posts are blocked even with a confirm code |
| ⏱️ **Rate guard** | 30s gap between writes, daily write cap — no spam-filter triggers |
| 🚫 **No karma farming** | No auto-vote, no auto-comment spam. That is vote manipulation and gets accounts banned |
| ⚠️ **New-account warnings** | Preview auto-checks account age/karma and warns before risky posts |
| 🌱 **Karma helper** | `find_karma_opportunities` finds posts in your categories + ready comment-draft guide |
| 🤖 **Agent instructions** | Built-in MCP `instructions`, 4 ready prompts, and a rules resource for any AI agent |

## 🚀 Quick Start

**1. Create a Reddit app** (2 minutes)
Go to [reddit.com/prefs/apps](https://www.reddit.com/prefs/apps) → **create another app** →
name `redditguard-mcp`, type **script**, redirect URI `http://localhost`.
Copy the **client ID** and **secret**.

**2. Get the server**
```bash
git clone https://github.com/XKaiiddo/redditguard-mcp.git
# or install as a package:
pip install git+https://github.com/XKaiiddo/redditguard-mcp.git
```

**3. Add it to your MCP client**

<details open>
<summary><b>OpenCode</b> (<code>opencode.json</code>)</summary>

```json
{
  "mcp": {
    "servers": {
      "reddit": {
        "type": "local",
        "command": ["python3", "/path/to/redditguard-mcp/server.py"],
        "environment": {
          "REDDIT_CLIENT_ID": "your-client-id",
          "REDDIT_CLIENT_SECRET": "your-secret",
          "REDDIT_USERNAME": "your-username",
          "REDDIT_PASSWORD": "your-password"
        },
        "enabled": true
      }
    }
  }
}
```
</details>

<details>
<summary><b>Claude Code / Cursor / generic MCP</b></summary>

```json
{
  "mcpServers": {
    "reddit": {
      "command": "python3",
      "args": ["/path/to/redditguard-mcp/server.py"],
      "env": {
        "REDDIT_CLIENT_ID": "your-client-id",
        "REDDIT_CLIENT_SECRET": "your-secret",
        "REDDIT_USERNAME": "your-username",
        "REDDIT_PASSWORD": "your-password"
      }
    }
  }
}
```
</details>

> 🔐 Credentials go in **environment variables only** — never in code, never in chat.
> Reddit blocks API reads without credentials (HTTP 403), so even read tools need the app keys.
> Optional: `REDDIT_DAILY_WRITE_CAP` (default `20`).

## 🗣️ What to tell your AI

You never call tools by hand. Talk in simple words — full prompt list in **[docs/USAGE.md](docs/USAGE.md)**:

> *"Research Reddit for 'captcha solver'. Top posts this month, which communities, what problems do people have?"*

> *"Research r/SideProject fully — rules, top posts, is my project post allowed?"*

> *"Write a post for r/SideProject in easy English. Show me the preview first. Do not post until I say yes."*

> *"Find new posts where people ask for feedback. Draft helpful comments. I approve each one before posting."*

## 🛡️ Safe Posting Flow

```
┌─────────────┐   ┌──────────────────┐   ┌─────────────────┐   ┌──────────────┐
│ 1. Agent    │ → │ 2. RedditGuard   │ → │ 3. YOU see the  │ → │ 4. You say   │
│ preview_post│   │ rules + safety + │   │ preview + risk  │   │ "yes, post"  │
│             │   │ easy-English     │   │ score           │   │              │
└─────────────┘   └──────────────────┘   └─────────────────┘   └──────┬───────┘
                                                                      ↓
                                                        create_post + confirm code
                                                                      ↓
                                                                 ✅ Post live
```

## 🧰 118 Tools

<details open>
<summary><b>🔍 Research & Read (25)</b></summary>

| Tool | What it does |
|---|---|
| `research_topic` | Top posts + communities + where discussion happens, for any topic |
| `research_subreddit` | Info + rules + top posts + flairs of a community, one call |
| `search_posts` / `search_comments` | Search across Reddit or inside one community |
| `search_subreddits` / `search_users` | Find communities and users |
| `get_subreddit_info` / `get_subreddit_rules` | Community info and official rules |
| `get_posts` / `get_trending` | Hot / new / top / rising, and r/popular trending |
| `get_post` / `get_comment_thread` | Post with comments, single thread with replies |
| `get_user_profile` / `get_user_posts` / `get_user_comments` | User history |
| `get_user_trophies` | User awards |
| `get_wiki_page` / `get_post_flairs` / `get_moderators` | Wiki, flairs, mod list |
| `get_duplicates` | Check if a link was already posted |
| `analyze_account_health` | Age, karma, ban-risk level, safe advice |
| `best_time_to_post` | Best posting hours from top posts |
| `get_live_thread` | Live thread info |
| `my_profile` / `my_subscriptions` / `get_inbox` | Your account |
| `get_karma_breakdown` / `get_saved` / `get_my_posts` / `get_my_comments` | Your karma and content |
</details>

<details open>
<summary><b>🛡️ Safety (2)</b></summary>

| Tool | What it does |
|---|---|
| `check_post_safety` | Risk score Low / Medium / High with clear reasons |
| `preview_post` | **Step 1 of posting** — safety + live rules + preview + confirm code |
</details>

<details>
<summary><b>✍️ Write — user confirms first (40+)</b></summary>

| Tool | What it does |
|---|---|
| `create_post` | Post — only with user confirm + preview code |
| `create_comment` | Comment / reply — only after user confirms |
| `edit_post` / `delete_thing` | Edit or delete your content |
| `crosspost` | Crosspost — rules check + confirm first |
| `vote` | Vote — only on explicit user instruction per post |
| `save` / `subscribe` | Save content, join communities |
| `send_message` / `mark_inbox_read` | Private messages |
| `report` / `block_user` | Report content, block users |
| `set_post_flair` | Set flair on your post |
| `get_modqueue` / `mod_action` | Moderation: approve / remove / lock / sticky / nsfw / spoiler |
| `get_account_settings` | Full account snapshot: display name, bio, avatar, all preferences |
| `update_display_name` / `update_bio` / `update_avatar` | Profile identity (username itself can never change — Reddit policy) |
| `set_privacy` | Hide from search, active communities, public votes |
| `set_content_prefs` / `set_feed_prefs` | NSFW labels, autoplay, sort, flairs, ad/feed options |
| `set_notification_prefs` | Email/notification toggles |
| `set_language_region` / `manage_social_links` | Language, region, profile social links |
</details>

## 📁 Project Structure

```
redditguard-mcp/
├── server.py                  # run directly — zero dependencies
├── src/redditguard_mcp/       # installable package (pip / uvx)
├── assets/banner.svg          # banner
├── docs/USAGE.md              # what to tell your AI (copy-paste prompts)
├── docs/CUSTOM-AGENT.md       # use in OpenCode / Claude Code / your own agent
├── agents/                    # ready agent definitions + system prompt
├── examples/                  # MCP client configs
├── tests/test_server.py       # protocol + safety-gate tests
└── pyproject.toml
```

## 🧪 Tests

```bash
python3 -m pytest tests/ -q
```

Covers: MCP handshake, tool registry, confirm gate, safety scoring, vote protection.

## 🌱 Good Account Habits

- New account → **comments only** for the first weeks. Build real karma by helping people.
- Your own product → say it clearly: *"Disclosure: founder here."*
- Same community → max **one post per month** about the same project.
- No links in early posts. Name the project, let people ask.

## 🤝 Contributing

Issues and PRs welcome. Keep it zero-dependency and keep the safety gates strict.

## 📄 License

[MIT](LICENSE) — free to use. Built by [XKaiiddo](https://github.com/XKaiiddo) 🇮🇳

<div align="center">

**⭐ Star this repo if RedditGuard saved your account from a ban.**

</div>
