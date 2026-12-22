# How to use RedditGuard MCP — what to tell your AI

You do not call tools by hand. You talk to your AI agent in simple words.
The agent picks the right tools. Copy-paste these prompts.

## 1. Research a topic
> Research Reddit for "captcha solver". Show me the top posts of this month,
> which communities talk about it most, and what problems people have.

Agent uses: `research_topic`, `search_posts`, `search_comments`

## 2. Research a community before posting
> Research r/SideProject fully. Show me the rules, top posts this week,
> and tell me if my project post is allowed there.

Agent uses: `research_subreddit`, `get_subreddit_rules`, `best_time_to_post`

## 3. Check your account health
> Check my Reddit account health. How old is it, how much karma,
> and what can I safely do right now?

Agent uses: `analyze_account_health`, `my_profile`

## 4. Write a post (safe flow)
> Write a post for r/SideProject about my tool. Easy English only.
> First show me the preview with the safety check. Do not post until I say yes.

Agent uses: `preview_post` → shows you the preview → you confirm → `create_post`

## 5. Help people with comments (real karma)
> Find new posts in r/SideProject where people ask for feedback.
> Draft helpful comments in easy English. Show me each draft first.
> Post only the ones I approve.

Agent uses: `get_posts`, `get_post` → drafts → you confirm → `create_comment`

## 6. Find the best time to post
> What is the best time to post in r/SaaS? Check the top posts and tell me in IST.

Agent uses: `best_time_to_post`

## 7. Daily check
> Show me my inbox, my karma, and trending posts in my communities.

Agent uses: `get_inbox`, `get_karma_breakdown`, `get_trending`

## Rules for the agent (already built into the server)

1. **Never post without a preview + user confirm.** The server blocks it in code.
2. **High risk = no post.** Fix the post, preview again.
3. **Always read community rules first.**
4. **Easy English only** — short sentences, simple words.
5. **No auto-vote, no auto-comment spam, no karma farming.** Votes and comments
   need the user's confirm for each action.
6. **Slow down** — 30 seconds between write actions, daily cap on writes.

## Golden rules for your account

- New account → comments only for the first weeks.
- Your own product → write "Disclosure: founder here."
- Same community → max one post per month about the same project.
- No links in early posts. Name the project, let people ask.
