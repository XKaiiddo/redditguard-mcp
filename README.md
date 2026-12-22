# RedditGuard MCP 🛡️

**The safe Reddit MCP server for AI agents.**
Research Reddit. Check the rules. Preview every post. Post only after the user says yes.

One Python file. Zero dependencies. Works with OpenCode, Claude Code, Cursor, and any MCP client.

---

## Why RedditGuard?

Most Reddit tools just post. RedditGuard protects your account first:

- ✅ **Rules check** — reads the live rules of the community before you post
- ✅ **Safety check** — selling words, links, emoji titles, AI-style text, low karma, young account
- ✅ **Easy English check** — short sentences, simple words, English only
- ✅ **Confirm gate** — the agent shows a preview to the user. No confirm = no post. Ever.
- ✅ **Rate guard** — slow, human-speed actions. No spam-filter triggers.
- 🚫 **No karma farming** — no auto-vote, no auto-comment spam. That is vote manipulation and gets accounts banned. RedditGuard will not do it.

## 28 Tools

### 🔍 Research (read-only)
| Tool | What it does |
|---|---|
| `research_topic` | Top posts + communities + where people talk about a topic |
| `research_subreddit` | Info + rules + top posts + flairs of a community, in one call |
| `search_posts` | Search posts, in all of Reddit or one community |
| `search_subreddits` | Find communities |
| `search_users` | Find users |
| `get_subreddit_info` | Members, description, settings |
| `get_subreddit_rules` | The official rules — check before posting |
| `get_posts` | Hot / new / top / rising posts |
| `get_post` | One post with its comments |
| `get_user_profile` | Karma and account age |
| `get_user_posts` / `get_user_comments` | A user's history |
| `get_wiki_page` | Community wiki |
| `get_post_flairs` | Post flairs of a community |

### 🛡️ Safety
| Tool | What it does |
|---|---|
| `check_post_safety` | Risk score (Low / Medium / High) with clear reasons |
| `preview_post` | **Step 1 of posting.** Safety + rules + preview + confirm code |

### ✍️ Write (user must confirm first)
| Tool | What it does |
|---|---|
| `create_post` | Post — only with `user_confirmed` + preview `confirm_code` |
| `create_comment` | Comment or reply — only after user confirms |
| `edit_post` / `delete_thing` | Edit or delete your post/comment |
| `vote` | Vote — only when the user asks for that exact post |
| `save` / `subscribe` | Save posts, join communities |
| `send_message` | Private message |
| `my_profile` / `my_subscriptions` / `get_inbox` / `mark_inbox_read` | Your account |

## How posting works (safe flow)

```
1. Agent calls preview_post
2. RedditGuard checks: community rules + safety + easy English
3. Agent shows the preview to YOU
4. You say "yes, post it"
5. Agent calls create_post with your confirm code
6. Post goes live
```

If the risk is **High**, posting is blocked — even with a confirm code. Fix the post first.

## Setup (2 minutes)

1. Go to https://www.reddit.com/prefs/apps → **create another app**
2. Name: `redditguard-mcp` · Type: **script** · Redirect URI: `http://localhost`
3. Copy your **client ID** and **secret**
4. Add the server to your MCP client (examples below)
5. Put credentials in **environment variables only** — never in code, never in chat

> Reddit blocks API reads without credentials (HTTP 403), so even read tools need the app keys.

### OpenCode (`opencode.json`)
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

### Claude Code / Cursor / generic MCP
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

Optional: `REDDIT_DAILY_WRITE_CAP` (default 20) — max write actions per day.

## Good account habits

- New account? **Comments only** for the first weeks. Build real karma by helping people.
- Never post the same text in many communities.
- Your own product? Say it clearly: *"Disclosure: founder here."*
- One good post a month beats ten spam posts.

## License

MIT — free to use. Built by [XKaiiddo](https://github.com/XKaiiddo) 🇮🇳
