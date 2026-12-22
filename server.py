#!/usr/bin/env python3
"""RedditGuard MCP server — zero-dependency, stdio JSON-RPC (MCP).

Read tools work with app credentials; write tools need a Reddit "script" app
plus the account username/password, supplied ONLY via environment variables:
  REDDIT_CLIENT_ID, REDDIT_CLIENT_SECRET, REDDIT_USERNAME, REDDIT_PASSWORD
Optional: REDDIT_USER_AGENT

Create the app at https://www.reddit.com/prefs/apps (type: script).
Never hardcode credentials in this file.
"""
import base64
import hashlib
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

VERSION = "4.1.0"
UA = os.environ.get("REDDIT_USER_AGENT") or "redditguard-mcp/1.0 by XKaiiddo"
_token = {"value": None, "expires": 0}


def _creds():
    return (os.environ.get("REDDIT_CLIENT_ID", ""), os.environ.get("REDDIT_CLIENT_SECRET", ""),
            os.environ.get("REDDIT_USERNAME", ""), os.environ.get("REDDIT_PASSWORD", ""))


def _get_token():
    if _token["value"] and time.time() < _token["expires"] - 60:
        return _token["value"]
    cid, secret, user, pw = _creds()
    if not cid or not secret:
        raise RuntimeError(
            "Reddit credentials missing. Create a 'script' app at "
            "https://www.reddit.com/prefs/apps and set REDDIT_CLIENT_ID, "
            "REDDIT_CLIENT_SECRET, REDDIT_USERNAME, REDDIT_PASSWORD in the MCP env.")
    if user and pw:
        body = urllib.parse.urlencode({"grant_type": "password", "username": user, "password": pw})
    else:
        body = urllib.parse.urlencode({"grant_type": "client_credentials"})
    req = urllib.request.Request(
        "https://www.reddit.com/api/v1/access_token", data=body.encode(),
        headers={"Authorization": "Basic " + base64.b64encode(f"{cid}:{secret}".encode()).decode(),
                 "User-Agent": UA, "Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.loads(r.read().decode())
    if "access_token" not in data:
        raise RuntimeError(f"Reddit auth failed: {data.get('error', 'unknown error')}")
    _token["value"] = data["access_token"]
    _token["expires"] = time.time() + int(data.get("expires_in", 3600))
    return _token["value"]


def api(path, params=None, data=None, method=None):
    url = "https://oauth.reddit.com" + path
    if params:
        url += "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, method=method or ("POST" if body else "GET"),
                                 headers={"Authorization": "Bearer " + _get_token(), "User-Agent": UA,
                                          "Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read().decode()
            return json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as e:
        detail = e.read().decode()[:500]
        raise RuntimeError(f"Reddit API HTTP {e.code} on {path}: {detail}")


def _listing(resp, limit=25):
    out = []
    for child in (resp.get("data", {}).get("children", []) if isinstance(resp, dict) else []):
        d = child.get("data", {})
        out.append({k: d.get(k) for k in
                    ("id", "name", "title", "author", "subreddit", "score", "upvote_ratio",
                     "num_comments", "created_utc", "permalink", "url", "selftext", "body",
                     "link_flair_text", "over_18", "stickied", "locked") if d.get(k) is not None})
        if len(out) >= limit:
            break
    return out


def _need_write():
    _, _, user, pw = _creds()
    if not user or not pw:
        raise RuntimeError("Write tools need REDDIT_USERNAME + REDDIT_PASSWORD (script app owner account).")


# ---------------- tools ----------------

def t_search_posts(a):
    q = a["query"]; limit = int(a.get("limit", 25))
    path = f"/r/{a['subreddit']}/search" if a.get("subreddit") else "/search"
    return _listing(api(path, {"q": q, "limit": limit, "sort": a.get("sort", "relevance"),
                               "t": a.get("time", "all"), "restrict_sr": 1 if a.get("subreddit") else 0}), limit)


def t_search_subreddits(a):
    resp = api("/subreddits/search", {"q": a["query"], "limit": int(a.get("limit", 25))})
    return [{"name": c["data"].get("display_name"), "title": c["data"].get("title"),
             "subscribers": c["data"].get("subscribers"),
             "description": (c["data"].get("public_description") or "")[:300]}
            for c in resp.get("data", {}).get("children", [])]


def t_search_users(a):
    resp = api("/users/search", {"q": a["query"], "limit": int(a.get("limit", 25))})
    return [{"name": c["data"].get("name"), "total_karma": c["data"].get("total_karma"),
             "created_utc": c["data"].get("created_utc")}
            for c in resp.get("data", {}).get("children", [])]


def t_get_subreddit_info(a):
    d = api(f"/r/{a['subreddit']}/about").get("data", {})
    return {k: d.get(k) for k in ("display_name", "title", "public_description", "subscribers",
                                  "active_user_count", "created_utc", "over18", "submission_type",
                                  "allow_images", "allow_videos", "lang")}


def t_get_subreddit_rules(a):
    resp = api(f"/r/{a['subreddit']}/about/rules")
    return [{"short_name": r.get("short_name"), "description": r.get("description"),
             "violation_reason": r.get("violation_reason")} for r in resp.get("rules", [])]


def t_get_posts(a):
    sort = a.get("sort", "hot"); limit = int(a.get("limit", 25))
    path = f"/r/{a['subreddit']}/{sort}" if a.get("subreddit") else f"/{sort}"
    return _listing(api(path, {"limit": limit, "t": a.get("time", "day")}), limit)


def t_get_post(a):
    resp = api(f"/comments/{a['post_id']}", {"limit": int(a.get("comment_limit", 50)),
                                              "sort": a.get("sort", "top")})
    post = _listing(resp[0], 1) if resp else []
    comments = _listing(resp[1], int(a.get("comment_limit", 50))) if len(resp) > 1 else []
    return {"post": post[0] if post else None, "comments": comments}


def t_get_user_profile(a):
    d = api(f"/user/{a['username']}/about").get("data", {})
    return {k: d.get(k) for k in ("name", "total_karma", "link_karma", "comment_karma",
                                  "created_utc", "is_mod", "is_gold", "verified", "has_verified_email")}


def t_get_user_posts(a):
    limit = int(a.get("limit", 25))
    return _listing(api(f"/user/{a['username']}/submitted",
                        {"limit": limit, "sort": a.get("sort", "new")}), limit)


def t_get_user_comments(a):
    limit = int(a.get("limit", 25))
    return _listing(api(f"/user/{a['username']}/comments",
                        {"limit": limit, "sort": a.get("sort", "new")}), limit)


def t_get_wiki_page(a):
    d = api(f"/r/{a['subreddit']}/wiki/{a.get('page', 'index')}").get("data", {})
    return {"content_md": (d.get("content_md") or "")[:8000]}


def t_get_post_flairs(a):
    resp = api(f"/r/{a['subreddit']}/api/link_flair_v2")
    return [{"id": f.get("id"), "text": f.get("text")} for f in resp] if isinstance(resp, list) else resp


def t_my_profile(a):
    _need_write()
    d = api("/api/v1/me")
    return {k: d.get(k) for k in ("name", "total_karma", "link_karma", "comment_karma",
                                  "created_utc", "has_mail", "inbox_count")}


def t_my_subscriptions(a):
    _need_write()
    resp = api("/subreddits/mine/subscriber", {"limit": int(a.get("limit", 100))})
    return [c["data"].get("display_name") for c in resp.get("data", {}).get("children", [])]


def t_get_inbox(a):
    _need_write()
    limit = int(a.get("limit", 25))
    return _listing(api("/message/inbox", {"limit": limit}), limit)


def t_create_post(a):
    _need_write()
    code = _confirm_code(a["subreddit"], a["title"], a.get("text", ""))
    pend = _pending.get(code)
    if not a.get("user_confirmed") or a.get("confirm_code") != code or not pend:
        raise RuntimeError("Confirmation gate: first call preview_post, show the preview to the user, "
                           "and only after the user confirms call create_post with "
                           "user_confirmed=true and the confirm_code from the preview.")
    if pend["risk"] == "High":
        raise RuntimeError("Safety gate: preview risk was High. Fix the issues and preview again — posting blocked.")
    if time.time() - pend["ts"] > 1800:
        raise RuntimeError("Preview expired (30 min). Run preview_post again and re-confirm with the user.")
    _rate_guard("create_post")
    data = {"sr": a["subreddit"], "kind": "link" if a.get("url") else "self",
            "title": a["title"], "text": a.get("text", ""), "url": a.get("url", ""),
            "nsfw": bool(a.get("nsfw", False)), "spoiler": bool(a.get("spoiler", False)),
            "flair_id": a.get("flair_id", ""), "flair_text": a.get("flair_text", ""),
            "api_type": "json", "resubmit": True, "sendreplies": True}
    resp = api("/api/submit", data={k: v for k, v in data.items() if v != ""})
    errs = resp.get("json", {}).get("errors", [])
    if errs:
        raise RuntimeError(f"Reddit rejected post: {errs}")
    d = resp.get("json", {}).get("data", {})
    return {"id": d.get("id"), "name": d.get("name"), "url": d.get("url")}


def t_edit_post(a):
    _need_write()
    resp = api("/api/editusertext", data={"thing_id": a["thing_id"], "text": a["text"], "api_type": "json"})
    return {"ok": not resp.get("json", {}).get("errors")}


def t_delete_thing(a):
    _need_write()
    api("/api/del", data={"id": a["thing_id"]})
    return {"ok": True, "deleted": a["thing_id"]}


def t_create_comment(a):
    _need_write()
    if not a.get("user_confirmed"):
        raise RuntimeError("Confirmation gate: show the comment text to the user first; "
                           "only post after the user confirms (user_confirmed=true).")
    eng = _english_easy(a.get("text", ""))
    if eng:
        raise RuntimeError("Easy-English check failed: " + "; ".join(eng))
    _rate_guard("create_comment")
    resp = api("/api/comment", data={"thing_id": a["thing_id"], "text": a["text"], "api_type": "json"})
    errs = resp.get("json", {}).get("errors", [])
    if errs:
        raise RuntimeError(f"Reddit rejected comment: {errs}")
    things = resp.get("json", {}).get("data", {}).get("things", [])
    return {"id": things[0]["data"].get("id") if things else None,
            "name": things[0]["data"].get("name") if things else None}


def t_vote(a):
    _need_write()
    if not a.get("user_confirmed"):
        raise RuntimeError("Votes only on explicit user instruction for this exact post (user_confirmed=true). "
                           "Automatic voting / karma farming is vote manipulation and is not supported.")
    _rate_guard("vote")
    direction = int(a["direction"])
    if direction not in (-1, 0, 1):
        raise RuntimeError("direction must be 1 (up), 0 (clear) or -1 (down)")
    api("/api/vote", data={"id": a["thing_id"], "dir": direction})
    return {"ok": True}


def t_save(a):
    _need_write()
    api("/api/save" if a.get("save", True) else "/api/unsave", data={"id": a["thing_id"]})
    return {"ok": True}


def t_subscribe(a):
    _need_write()
    api("/api/subscribe", data={"sr_name": a["subreddit"],
                                "action": "sub" if a.get("subscribe", True) else "unsub"})
    return {"ok": True}


def t_send_message(a):
    _need_write()
    resp = api("/api/compose", data={"to": a["to"], "subject": a["subject"],
                                     "text": a["text"], "api_type": "json"})
    errs = resp.get("json", {}).get("errors", [])
    if errs:
        raise RuntimeError(f"Reddit rejected message: {errs}")
    return {"ok": True}


def t_mark_inbox_read(a):
    _need_write()
    api("/api/read_all_messages", data={})
    return {"ok": True}


SELLING = ["buy now", "discount", "coupon", "dm me", "link in bio", "check my product",
           "pricing", "limited offer", "sign up now", "free trial", "promo code"]
AI_PATTERNS = ["game-changer", "game changer", "revolutionary", "the one thing that",
               "in today's fast-paced", "unlock the power", "supercharge"]


def t_check_post_safety(a):
    """Offline 7-check safe-post analysis (reddit-safe-post skill). No API call."""
    title = a.get("title", ""); text = a.get("text", ""); sub = a.get("subreddit", "")
    issues = []; score = 0
    head = (title + " " + text[:400]).lower()
    for w in SELLING:
        if w in head:
            issues.append(f"Selling language in title/first lines: '{w}'"); score += 2
    for w in AI_PATTERNS:
        if w in (title + text).lower():
            issues.append(f"AI-pattern phrase: '{w}'"); score += 1
    if re.search(r"https?://|www\.|\.com|\.io|\.eu\.org", title + " " + text):
        issues.append("Link/domain in post — filter risk on young accounts; remove URL, name only"); score += 2
    if len(re.findall(r"[\U0001F300-\U0001FAFF☀-➿]", title)) > 0:
        issues.append("Emoji in title — automated-filter trigger"); score += 1
    if a.get("is_own_product") and "disclosure" not in text.lower() and "founder" not in text.lower():
        issues.append("Own product but no disclosure (add: 'Disclosure: founder here')"); score += 2
    if len(text) < 300:
        issues.append("Body very short (<300 chars) — low-effort risk, add story/lesson/numbers"); score += 1
    if sub.lower() == "saas":
        issues.append("r/SaaS: max 1 mention / 3 links per 60 days, no selling/soliciting — verify last mention date")
    karma = a.get("account_karma"); age = a.get("account_age_days")
    if karma is not None and int(karma) < 50:
        issues.append(f"Low karma ({karma}) — high filter/ban risk, comments-only warming first"); score += 3
    if age is not None and int(age) < 30:
        issues.append(f"Young account ({age} days) — high filter risk"); score += 2
    risk = "High" if score >= 4 else ("Medium" if score >= 2 else "Low")
    return {"risk": risk, "score": score, "issues": issues,
            "verdict": "DO NOT POST — fix issues first" if risk == "High" else
                       ("Post with caution" if risk == "Medium" else "Looks safe (never zero risk)")}


# ---------------- safety gate: preview -> user confirms -> post ----------------
_pending = {}
_write_log = []


def _confirm_code(subreddit, title, text):
    raw = (subreddit.lower() + "|" + title.strip() + "|" + text.strip()).encode()
    return hashlib.sha256(raw).hexdigest()[:10]


def _english_easy(text):
    words = re.findall(r"[A-Za-z']+", text)
    if not words:
        return ["No English text found — posts must be in easy English only"]
    non_ascii = len([c for c in text if ord(c) > 127 and not c.isspace()])
    issues = []
    if non_ascii > max(10, len(text) // 20):
        issues.append("Text has lots of non-English characters — use easy English only")
    sentences = [x for x in re.split(r"[.!?]+", text) if x.strip()]
    if sentences:
        avg = len(words) / len(sentences)
        if avg > 22:
            issues.append(f"Sentences too long (avg {avg:.0f} words) — use short, easy English sentences")
    long_words = [w for w in words if len(w) > 14]
    if len(long_words) > 5:
        issues.append("Too many very long words — keep English simple and easy to understand")
    return issues


def _rate_guard(action):
    now = time.time()
    _write_log[:] = [t for t in _write_log if now - t < 86400]
    daily_cap = int(os.environ.get("REDDIT_DAILY_WRITE_CAP", "20"))
    if len(_write_log) >= daily_cap:
        raise RuntimeError(f"Daily write cap reached ({daily_cap}). This protects your account from spam filters.")
    if _write_log and now - _write_log[-1] < 30:
        raise RuntimeError("Slow down: wait 30 seconds between write actions (Reddit spam-filter protection).")
    _write_log.append(now)


def t_preview_post(a):
    """Step 1 of posting: full safety + rules preview. Returns a confirmation code.
    Show this preview to the USER. Only after the user confirms, call create_post
    with user_confirmed=true and this confirm_code."""
    safety = t_check_post_safety(a)
    eng = _english_easy((a.get("title", "") + ". " + a.get("text", "")))
    if eng:
        safety["issues"] = safety["issues"] + eng
        safety["score"] += len(eng)
        safety["risk"] = "High" if safety["score"] >= 4 else ("Medium" if safety["score"] >= 2 else "Low")
    rules = None
    try:
        rules = t_get_subreddit_rules(a)
    except Exception as e:
        rules = f"Could not fetch live rules ({e}). Check r/{a.get('subreddit')}/about/rules manually before posting."
    code = _confirm_code(a["subreddit"], a["title"], a.get("text", ""))
    _pending[code] = {"subreddit": a["subreddit"], "title": a["title"], "text": a.get("text", ""),
                      "risk": safety["risk"], "ts": time.time()}
    return {"account_warnings": _account_warnings(a.get("username")),
            "preview": {"subreddit": "r/" + a["subreddit"], "title": a["title"],
                        "text": a.get("text", "")},
            "safety": safety, "community_rules": rules,
            "confirm_code": code,
            "next_step": "Show this preview to the user. Post ONLY if the user confirms, "
                         "then call create_post with user_confirmed=true and confirm_code. "
                         "If risk is High, do not post even if asked — fix the issues first."}


def t_research_topic(a):
    """Advanced Reddit research: posts + communities + top discussion for a topic."""
    q = a["query"]; limit = int(a.get("limit", 15))
    posts = t_search_posts({"query": q, "sort": "top", "time": a.get("time", "month"), "limit": limit})
    subs = t_search_subreddits({"query": q, "limit": 10})
    by_sub = {}
    for post in posts:
        by_sub[post.get("subreddit")] = by_sub.get(post.get("subreddit"), 0) + 1
    return {"query": q, "top_posts": posts, "communities": subs,
            "most_active_communities": sorted(by_sub.items(), key=lambda x: -x[1])}


def t_research_subreddit(a):
    """Full community research: info + rules + top posts + flairs in one call."""
    out = {"info": t_get_subreddit_info(a)}
    try:
        out["rules"] = t_get_subreddit_rules(a)
    except Exception as e:
        out["rules"] = f"unavailable: {e}"
    out["top_posts_this_week"] = t_get_posts({"subreddit": a["subreddit"], "sort": "top",
                                              "time": "week", "limit": int(a.get("limit", 10))})
    try:
        out["flairs"] = t_get_post_flairs(a)
    except Exception:
        out["flairs"] = []
    return out


# ---------------- advanced tools (v3) ----------------

def t_search_comments(a):
    limit = int(a.get("limit", 25))
    resp = api("/search", {"q": a["query"], "type": "comment", "limit": limit,
                           "sort": a.get("sort", "relevance"), "t": a.get("time", "all")})
    return _listing(resp, limit)


def t_get_trending(a):
    limit = int(a.get("limit", 25))
    return _listing(api("/r/popular/hot", {"limit": limit}), limit)


def t_get_moderators(a):
    resp = api(f"/r/{a['subreddit']}/about/moderators")
    return [{"name": c["data"].get("name"), "permissions": c["data"].get("mod_permissions")}
            for c in resp.get("data", {}).get("children", [])]


def t_get_user_trophies(a):
    resp = api(f"/api/v1/user/{a['username']}/trophies")
    return [{"name": t["data"].get("name"), "description": t["data"].get("description")}
            for t in resp.get("data", {}).get("trophies", [])]


def t_get_karma_breakdown(a):
    _need_write()
    resp = api("/api/v1/me/karma")
    return resp.get("data", resp)


def t_get_saved(a):
    _need_write()
    limit = int(a.get("limit", 25))
    return _listing(api(f"/user/{_creds()[2]}/saved", {"limit": limit}), limit)


def t_get_my_posts(a):
    _need_write()
    return t_get_user_posts({"username": _creds()[2], "limit": int(a.get("limit", 25)),
                             "sort": a.get("sort", "new")})


def t_get_my_comments(a):
    _need_write()
    return t_get_user_comments({"username": _creds()[2], "limit": int(a.get("limit", 25)),
                                "sort": a.get("sort", "new")})


def t_get_duplicates(a):
    limit = int(a.get("limit", 25))
    return _listing(api(f"/duplicates/{a['post_id']}", {"limit": limit}), limit)


def t_get_comment_thread(a):
    resp = api(f"/comments/{a['post_id']}/_/{a['comment_id']}",
               {"limit": int(a.get("limit", 50)), "depth": int(a.get("depth", 5))})
    return {"post": (_listing(resp[0], 1) or [None])[0] if resp else None,
            "thread": _listing(resp[1], int(a.get("limit", 50))) if len(resp) > 1 else []}


def t_report(a):
    _need_write()
    if not a.get("user_confirmed"):
        raise RuntimeError("Reports only on explicit user instruction (user_confirmed=true).")
    api("/api/report", data={"thing_id": a["thing_id"], "reason": a["reason"]})
    return {"ok": True}


def t_block_user(a):
    _need_write()
    if not a.get("user_confirmed"):
        raise RuntimeError("Block/unblock only on explicit user instruction (user_confirmed=true).")
    if a.get("block", True):
        api("/api/block_user", data={"name": a["username"]})
    else:
        api("/api/unfriend", data={"type": "enemy", "name": a["username"],
                                   "container": f"t2_{a['username']}"})
    return {"ok": True}


def t_set_post_flair(a):
    _need_write()
    if not a.get("user_confirmed"):
        raise RuntimeError("Flair change only after user confirms (user_confirmed=true).")
    api(f"/r/{a['subreddit']}/api/selectflair",
        data={"link": a["thing_id"], "flair_template_id": a["flair_id"],
              "text": a.get("flair_text", "")})
    return {"ok": True}


def t_get_modqueue(a):
    _need_write()
    limit = int(a.get("limit", 25))
    return _listing(api(f"/r/{a['subreddit']}/about/modqueue", {"limit": limit}), limit)


def t_mod_action(a):
    _need_write()
    if not a.get("user_confirmed"):
        raise RuntimeError("Moderator actions only on explicit user instruction (user_confirmed=true).")
    action = a["action"]
    routes = {"approve": "/api/approve", "remove": "/api/remove", "spam": "/api/remove",
              "lock": "/api/lock", "unlock": "/api/unlock", "sticky": "/api/set_subreddit_sticky",
              "nsfw": "/api/marknsfw", "spoiler": "/api/spoiler"}
    if action not in routes:
        raise RuntimeError(f"action must be one of: {', '.join(routes)}")
    data = {"id": a["thing_id"]}
    if action == "spam":
        data["spam"] = True
    if action == "sticky":
        data["state"] = True
    api(routes[action], data=data)
    return {"ok": True, "action": action}


def t_crosspost(a):
    _need_write()
    if not a.get("user_confirmed"):
        raise RuntimeError("Crosspost only after user confirms (user_confirmed=true). "
                           "Check target community rules first with preview_post.")
    _rate_guard("crosspost")
    resp = api("/api/submit", data={"sr": a["subreddit"], "kind": "crosspost",
                                    "crosspost_fullname": a["thing_id"],
                                    "title": a["title"], "api_type": "json"})
    errs = resp.get("json", {}).get("errors", [])
    if errs:
        raise RuntimeError(f"Reddit rejected crosspost: {errs}")
    d = resp.get("json", {}).get("data", {})
    return {"id": d.get("id"), "url": d.get("url")}


def t_get_live_thread(a):
    d = api(f"/live/{a['thread_id']}/about").get("data", {})
    return {k: d.get(k) for k in ("title", "description", "state", "viewer_count", "created_utc")}


def t_analyze_account_health(a):
    """Account health report: age, karma, posting pace, ban-risk advice."""
    prof = t_get_user_profile(a)
    created = prof.get("created_utc") or 0
    age_days = int((time.time() - created) / 86400) if created else None
    karma = prof.get("total_karma") or 0
    if karma < 50 or (age_days is not None and age_days < 30):
        level, advice = "Fragile", "Comments only. No links, no promo posts. Help people, build real karma."
    elif karma < 500:
        level, advice = "Growing", "One value post per community per month max. Always preview + rules check."
    else:
        level, advice = "Established", "Normal posting with preview + rules check. Still no spam, ever."
    return {"username": prof.get("name"), "account_age_days": age_days, "total_karma": karma,
            "link_karma": prof.get("link_karma"), "comment_karma": prof.get("comment_karma"),
            "health": level, "advice": advice}


def t_best_time_to_post(a):
    """Estimate best posting hours from top posts of a community (UTC)."""
    posts = t_get_posts({"subreddit": a["subreddit"], "sort": "top", "time": "month", "limit": 100})
    hours = {}
    for post in posts:
        ts = post.get("created_utc")
        if ts:
            h = time.gmtime(ts).tm_hour
            hours[h] = hours.get(h, 0) + (post.get("score") or 1)
    ranked = sorted(hours.items(), key=lambda x: -x[1])[:5]
    return {"subreddit": a["subreddit"], "best_hours_utc": [h for h, _ in ranked],
            "note": "Based on score-weighted top posts of the last month. Times are UTC."}


# ---------------- v4: warnings, karma helper, 100+ tools ----------------

def _account_warnings(username=None):
    warnings = []
    try:
        health = t_analyze_account_health({"username": username or _creds()[2]})
    except Exception:
        return warnings
    if health["health"] == "Fragile":
        warnings.append(
            f"⚠️ NEW/LOW-KARMA ACCOUNT WARNING: @{health['username']} is {health['account_age_days']} days old "
            f"with {health['total_karma']} karma. Posting promo/links now can trigger Reddit spam filters "
            "and a PERMANENT BAN. Safe plan: helpful comments only for some weeks, no links, no product posts.")
    elif health["health"] == "Growing":
        warnings.append(
            f"⚠️ GROWING ACCOUNT: {health['total_karma']} karma. One value post per community per month max, "
            "always rules-check + preview first.")
    return warnings


def t_find_karma_opportunities(a):
    """LEGAL karma growth: find posts in the user's interest categories where a
    genuinely helpful comment fits. Returns posts + a ready comment DRAFT guide.
    The agent shows drafts to the user; posting needs user confirm per comment.
    No auto-commenting, no copy-paste spam — every comment must be real help."""
    categories = a.get("categories") or ["SideProject", "SaaS", "startups", "Entrepreneur"]
    limit = int(a.get("limit", 5))
    opportunities = []
    for sub in categories:
        try:
            posts = t_get_posts({"subreddit": sub, "sort": "new", "limit": 25})
        except Exception:
            continue
        for post in posts:
            title = (post.get("title") or "").lower()
            if any(k in title for k in ("feedback", "help", "how do", "advice", "struggling",
                                        "roast", "review", "question", "stuck")):
                opportunities.append({
                    "subreddit": sub, "post_id": post.get("id"), "title": post.get("title"),
                    "permalink": "https://reddit.com" + (post.get("permalink") or ""),
                    "comments_now": post.get("num_comments"), "score": post.get("score"),
                    "comment_draft_guide": "Write 3-5 short easy-English lines: 1) one specific thing "
                    "you noticed in their post, 2) one useful tip from real experience, "
                    "3) one kind closing question. No links. No product mention. No copy-paste."})
            if len(opportunities) >= limit:
                break
        if len(opportunities) >= limit:
            break
    return {"warnings": _account_warnings(a.get("username")),
            "opportunities": opportunities,
            "rules": ["Show each draft to the user first", "Post only approved drafts",
                      "Max 5-10 helpful comments per day, spaced out",
                      "Never repeat the same comment", "Help first, karma follows"]}


def _simple(path_template, kind="listing", write=False, confirm=False):
    def fn(a):
        if write:
            _need_write()
            if confirm and not a.get("user_confirmed"):
                raise RuntimeError("User confirmation required (user_confirmed=true). "
                                   "Show the action to the user first.")
            _rate_guard("write")
        path = path_template
        for k, v in a.items():
            path = path.replace("{" + k + "}", str(v))
        if write:
            data = {k: v for k, v in a.items()
                    if k not in ("user_confirmed",) and "{" + k + "}" not in path_template}
            return api(path, data=data)
        params = {k: v for k, v in a.items() if "{" + k + "}" not in path_template}
        resp = api(path, params or None)
        if kind == "listing":
            return _listing(resp, int(a.get("limit", 25)))
        return resp
    return fn


# ---------------- v4.1: full account management ----------------
# NOTE: Reddit usernames can NEVER be changed (Reddit policy, no API exists).
# Display name, bio, avatar and all preferences below CAN be changed.

def _patch_prefs(fields):
    _need_write()
    url = "https://oauth.reddit.com/api/v1/me/prefs"
    req = urllib.request.Request(
        url, data=json.dumps(fields).encode(), method="PATCH",
        headers={"Authorization": "Bearer " + _get_token(), "User-Agent": UA,
                 "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read().decode()
            return json.loads(raw) if raw.strip() else {"ok": True}
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Reddit API HTTP {e.code} updating preferences: {e.read().decode()[:400]}")


def _confirm(a, what):
    if not a.get("user_confirmed"):
        raise RuntimeError(f"Show the change to the user first; only apply after they confirm "
                           f"(user_confirmed=true): {what}")


def t_get_account_settings(a):
    """Full account settings snapshot: profile + all preferences."""
    _need_write()
    me = api("/api/v1/me")
    prefs = api("/api/v1/me/prefs")
    sub = (me.get("subreddit") or {})
    return {"username": me.get("name"),
            "username_note": "Usernames can never be changed on Reddit. Display name can.",
            "display_name": sub.get("title"), "bio": sub.get("public_description"),
            "avatar_url": me.get("icon_img"), "snoovatar_url": me.get("snoovatar_img"),
            "email_verified": me.get("has_verified_email"),
            "karma": me.get("total_karma"), "preferences": prefs}


def t_update_display_name(a):
    _confirm(a, f"display name -> {a['display_name']}")
    _rate_guard("settings")
    return _patch_prefs({"display_name": a["display_name"]})


def t_update_bio(a):
    _confirm(a, "profile bio/about text")
    _rate_guard("settings")
    return _patch_prefs({"public_description": a["bio"][:200]})


def t_update_avatar(a):
    """Set profile avatar from an image URL (Reddit profile image endpoint)."""
    _confirm(a, "profile avatar image")
    _rate_guard("settings")
    resp = api("/api/v1/me/profile_image", data={"image_url": a["image_url"]})
    return {"ok": True, "result": resp,
            "note": "If Reddit rejects the URL, upload via reddit.com/settings/profile instead."}


def t_set_privacy(a):
    _confirm(a, "privacy settings")
    _rate_guard("settings")
    fields = {}
    if "hide_from_search" in a:
        fields["hide_from_search"] = bool(a["hide_from_search"])
    if "show_active_communities" in a:
        fields["show_active_communities"] = bool(a["show_active_communities"])
    if "show_location_based_recommendations" in a:
        fields["show_location_based_recommendations"] = bool(a["show_location_based_recommendations"])
    if "public_votes" in a:
        fields["public_votes"] = bool(a["public_votes"])
    return _patch_prefs(fields)


def t_set_content_prefs(a):
    _confirm(a, "content preferences")
    _rate_guard("settings")
    fields = {}
    for k in ("over_18", "label_nsfw", "video_autoplay", "show_stylesheets",
              "show_trending", "show_presence", "default_comment_sort",
              "monitor_mentions", "threaded_messages", "collapse_read_messages"):
        if k in a:
            fields[k] = a[k]
    return _patch_prefs(fields)


def t_set_notification_prefs(a):
    _confirm(a, "notification/email preferences")
    _rate_guard("settings")
    fields = {}
    for k in ("email_messages", "email_chat_request", "email_post_reply",
              "email_comment_reply", "email_upvote_post", "email_upvote_comment",
              "email_username_mention", "email_new_user_welcome",
              "email_digests", "email_unsubscribe_all"):
        if k in a:
            fields[k] = bool(a[k])
    return _patch_prefs(fields)


def t_set_feed_prefs(a):
    _confirm(a, "feed preferences")
    _rate_guard("settings")
    fields = {}
    for k in ("show_link_flair", "show_user_flair", "show_avatars",
              "show_twitter", "hide_ads", "organic", "min_link_score",
              "min_comment_score", "num_comments", "numsites"):
        if k in a:
            fields[k] = a[k]
    return _patch_prefs(fields)


def t_set_language_region(a):
    _confirm(a, "language/region settings")
    _rate_guard("settings")
    fields = {}
    if "lang" in a:
        fields["lang"] = a["lang"]
    if "country_code" in a:
        fields["country_code"] = a["country_code"]
    return _patch_prefs(fields)


def t_manage_social_links(a):
    _confirm(a, "profile social links")
    _rate_guard("settings")
    if a.get("action") == "add":
        return api("/api/v1/me/social_links", data={"type": a["type"], "url": a["url"]})
    return api("/api/v1/me/social_links", params={"type": a["type"]}, method="DELETE")


TOOLS = [
    ("search_posts", "Search posts (optionally inside one subreddit)", t_search_posts,
     {"query": "string", "subreddit": "string?", "sort": "relevance|hot|top|new|comments",
      "time": "hour|day|week|month|year|all", "limit": "int"}, ["query"]),
    ("search_subreddits", "Search subreddits by name/topic", t_search_subreddits,
     {"query": "string", "limit": "int"}, ["query"]),
    ("search_users", "Search Reddit users", t_search_users, {"query": "string", "limit": "int"}, ["query"]),
    ("get_subreddit_info", "Subreddit info: subscribers, description, settings", t_get_subreddit_info,
     {"subreddit": "string"}, ["subreddit"]),
    ("get_subreddit_rules", "Official rules of a subreddit — ALWAYS check before posting",
     t_get_subreddit_rules, {"subreddit": "string"}, ["subreddit"]),
    ("get_posts", "Posts from a subreddit or home feed (hot/new/top/rising/controversial)", t_get_posts,
     {"subreddit": "string?", "sort": "hot|new|top|rising|controversial", "time": "day|week|month|year|all",
      "limit": "int"}, []),
    ("get_post", "One post with its comments", t_get_post,
     {"post_id": "string", "comment_limit": "int", "sort": "top|best|new|controversial"}, ["post_id"]),
    ("get_user_profile", "User profile: karma, account age", t_get_user_profile,
     {"username": "string"}, ["username"]),
    ("get_user_posts", "A user's submitted posts", t_get_user_posts,
     {"username": "string", "sort": "new|hot|top", "limit": "int"}, ["username"]),
    ("get_user_comments", "A user's comments", t_get_user_comments,
     {"username": "string", "sort": "new|hot|top", "limit": "int"}, ["username"]),
    ("get_wiki_page", "Subreddit wiki page (default index)", t_get_wiki_page,
     {"subreddit": "string", "page": "string?"}, ["subreddit"]),
    ("get_post_flairs", "Available post flairs of a subreddit", t_get_post_flairs,
     {"subreddit": "string"}, ["subreddit"]),
    ("check_post_safety", "Offline 7-check safe-post analysis: selling language, links, AI patterns, "
     "disclosure, karma/age risk score. Run BEFORE create_post.", t_check_post_safety,
     {"subreddit": "string", "title": "string", "text": "string", "is_own_product": "bool",
      "account_karma": "int?", "account_age_days": "int?"}, ["subreddit", "title", "text"]),
    ("preview_post", "STEP 1 before posting: safety check + live community rules + easy-English check. "
     "Show preview to user; post only after user confirms with the confirm_code.", t_preview_post,
     {"subreddit": "string", "title": "string", "text": "string", "is_own_product": "bool",
      "account_karma": "int?", "account_age_days": "int?"}, ["subreddit", "title", "text"]),
    ("research_topic", "Advanced Reddit research on a topic: top posts, communities, where discussion happens",
     t_research_topic, {"query": "string", "time": "day|week|month|year|all", "limit": "int"}, ["query"]),
    ("research_subreddit", "Full community research: info + rules + top posts + flairs in one call",
     t_research_subreddit, {"subreddit": "string", "limit": "int"}, ["subreddit"]),
    ("my_profile", "Your own account profile (needs username/password)", t_my_profile, {}, []),
    ("my_subscriptions", "Subreddits you subscribe to", t_my_subscriptions, {"limit": "int"}, []),
    ("get_inbox", "Your inbox messages", t_get_inbox, {"limit": "int"}, []),
    ("create_post", "Create a self or link post. Run check_post_safety + get_subreddit_rules first!",
     t_create_post, {"subreddit": "string", "title": "string", "text": "string?", "url": "string?",
                     "nsfw": "bool", "spoiler": "bool", "flair_id": "string?", "flair_text": "string?",
                     "user_confirmed": "bool", "confirm_code": "string"},
     ["subreddit", "title", "user_confirmed", "confirm_code"]),
    ("edit_post", "Edit your post/comment text (thing_id like t3_xxx or t1_xxx)", t_edit_post,
     {"thing_id": "string", "text": "string"}, ["thing_id", "text"]),
    ("delete_thing", "Delete your post or comment", t_delete_thing, {"thing_id": "string"}, ["thing_id"]),
    ("create_comment", "Comment on a post (t3_xxx) or reply to a comment (t1_xxx). User must confirm first.",
     t_create_comment, {"thing_id": "string", "text": "string", "user_confirmed": "bool"},
     ["thing_id", "text", "user_confirmed"]),
    ("vote", "Vote: 1 up, 0 clear, -1 down. Only on explicit user instruction per post.", t_vote,
     {"thing_id": "string", "direction": "int", "user_confirmed": "bool"},
     ["thing_id", "direction", "user_confirmed"]),
    ("save", "Save or unsave a post/comment", t_save,
     {"thing_id": "string", "save": "bool"}, ["thing_id"]),
    ("subscribe", "Subscribe/unsubscribe a subreddit", t_subscribe,
     {"subreddit": "string", "subscribe": "bool"}, ["subreddit"]),
    ("send_message", "Send a private message", t_send_message,
     {"to": "string", "subject": "string", "text": "string"}, ["to", "subject", "text"]),
    ("search_comments", "Search comments across Reddit", t_search_comments,
     {"query": "string", "sort": "relevance|top|new", "time": "day|week|month|year|all", "limit": "int"}, ["query"]),
    ("get_trending", "Trending posts on Reddit right now (r/popular)", t_get_trending, {"limit": "int"}, []),
    ("get_moderators", "Moderator list of a community", t_get_moderators, {"subreddit": "string"}, ["subreddit"]),
    ("get_user_trophies", "A user's trophies/awards", t_get_user_trophies, {"username": "string"}, ["username"]),
    ("get_karma_breakdown", "Your karma by community", t_get_karma_breakdown, {}, []),
    ("get_saved", "Your saved posts/comments", t_get_saved, {"limit": "int"}, []),
    ("get_my_posts", "Your own posts", t_get_my_posts, {"sort": "new|hot|top", "limit": "int"}, []),
    ("get_my_comments", "Your own comments", t_get_my_comments, {"sort": "new|hot|top", "limit": "int"}, []),
    ("get_duplicates", "Duplicate posts of the same link (check before reposting)", t_get_duplicates,
     {"post_id": "string", "limit": "int"}, ["post_id"]),
    ("get_comment_thread", "One comment thread with replies", t_get_comment_thread,
     {"post_id": "string", "comment_id": "string", "limit": "int", "depth": "int"}, ["post_id", "comment_id"]),
    ("analyze_account_health", "Account health: age, karma, ban-risk level, safe advice",
     t_analyze_account_health, {"username": "string"}, ["username"]),
    ("best_time_to_post", "Best posting hours for a community (from top posts)", t_best_time_to_post,
     {"subreddit": "string"}, ["subreddit"]),
    ("report", "Report a post/comment (user must confirm)", t_report,
     {"thing_id": "string", "reason": "string", "user_confirmed": "bool"}, ["thing_id", "reason", "user_confirmed"]),
    ("block_user", "Block or unblock a user (user must confirm)", t_block_user,
     {"username": "string", "block": "bool", "user_confirmed": "bool"}, ["username", "user_confirmed"]),
    ("set_post_flair", "Set flair on your post (user must confirm)", t_set_post_flair,
     {"subreddit": "string", "thing_id": "string", "flair_id": "string", "flair_text": "string?",
      "user_confirmed": "bool"}, ["subreddit", "thing_id", "flair_id", "user_confirmed"]),
    ("crosspost", "Crosspost to another community (rules check + user confirm first)", t_crosspost,
     {"subreddit": "string", "thing_id": "string", "title": "string", "user_confirmed": "bool"},
     ["subreddit", "thing_id", "title", "user_confirmed"]),
    ("get_modqueue", "Moderation queue of your community (mod only)", t_get_modqueue,
     {"subreddit": "string", "limit": "int"}, ["subreddit"]),
    ("mod_action", "Mod action: approve/remove/spam/lock/unlock/sticky/nsfw/spoiler (user must confirm)",
     t_mod_action, {"thing_id": "string", "action": "string", "user_confirmed": "bool"},
     ["thing_id", "action", "user_confirmed"]),
    ("get_live_thread", "Live thread info", t_get_live_thread, {"thread_id": "string"}, ["thread_id"]),
    ("mark_inbox_read", "Mark all inbox messages read", t_mark_inbox_read, {}, []),
]
TOOL_MAP = {name: fn for name, _, fn, _, _ in TOOLS}

BULK_TOOLS = [
    # feeds & discovery
    ("get_all_posts", "r/all feed (hot/new/top)", "/r/all/{sort}"),
    ("get_popular_posts", "r/popular feed", "/r/popular/{sort}"),
    ("get_random_post", "A random post", "/r/random/hot"),
    ("get_controversial", "Controversial posts of a community", "/r/{subreddit}/controversial"),
    ("get_rising", "Rising posts of a community", "/r/{subreddit}/rising"),
    ("get_gilded", "Gilded/awarded posts", "/r/{subreddit}/gilded"),
    ("get_community_widgets", "Community sidebar widgets", "/r/{subreddit}/api/widgets"),
    ("get_community_emojis", "Community custom emojis", "/r/{subreddit}/api/emojis/all"),
    ("get_wiki_revisions", "Wiki revision history", "/r/{subreddit}/wiki/revisions"),
    ("get_wiki_pages", "All wiki pages of a community", "/r/{subreddit}/wiki/pages"),
    ("get_user_overview", "User overview (posts + comments mixed)", "/user/{username}/overview"),
    ("get_user_upvoted", "Posts a user upvoted (own account)", "/user/{username}/upvoted"),
    ("get_user_downvoted", "Posts a user downvoted (own account)", "/user/{username}/downvoted"),
    ("get_user_hidden", "Hidden posts (own account)", "/user/{username}/hidden"),
    ("get_user_gilded", "Gilded content of a user", "/user/{username}/gilded"),
    ("get_my_multireddits", "Your multireddits (custom feeds)", "/api/multi/mine"),
    ("get_multireddit", "One multireddit info", "/api/multi/user/{username}/m/{name}"),
    ("get_multireddit_posts", "Posts from a multireddit feed", "/user/{username}/m/{name}/{sort}"),
    ("get_friends", "Your friends list", "/prefs/friends"),
    ("get_blocked", "Your blocked users", "/prefs/blocked"),
    ("get_preferences", "Your account preferences", "/api/v1/me/prefs"),
    ("get_unread", "Unread inbox items", "/message/unread"),
    ("get_sent_messages", "Sent private messages", "/message/sent"),
    ("get_mentions", "Username mentions", "/message/mentions"),
    ("get_comment_replies_inbox", "Replies to your comments", "/message/comments"),
    ("get_post_replies_inbox", "Replies to your posts", "/message/selfreply"),
    ("get_modmail", "Modmail conversations (mod only)", "/r/{subreddit}/about/message/inbox"),
    ("get_mod_log", "Moderation log (mod only)", "/r/{subreddit}/about/log"),
    ("get_banned_users", "Banned users (mod only)", "/r/{subreddit}/about/banned"),
    ("get_muted_users", "Muted users (mod only)", "/r/{subreddit}/about/muted"),
    ("get_contributors", "Approved contributors (mod only)", "/r/{subreddit}/about/contributors"),
    ("get_wiki_contributors", "Wiki contributors (mod only)", "/r/{subreddit}/about/wikicontributors"),
    ("get_flair_list", "User flair list (mod only)", "/r/{subreddit}/api/flairlist"),
    ("get_flair_templates", "Flair templates", "/r/{subreddit}/api/user_flair_v2"),
    ("get_scheduled_posts", "Scheduled posts (mod only)", "/r/{subreddit}/about/scheduledposts"),
    ("get_collections", "Post collections of a community", "/api/v1/collections/subreddit_collections"),
    ("get_live_updates", "Live thread updates", "/live/{thread_id}"),
    ("search_communities_by_topic", "Communities by topic", "/api/subreddit_autocomplete_v2"),
]
for _name, _desc, _path in BULK_TOOLS:
    _props = {}
    _req = []
    for _k in ("subreddit", "username", "name", "sort", "thread_id"):
        if "{" + _k + "}" in _path:
            _props[_k] = "string"; _req.append(_k)
    _props["limit"] = "int"
    TOOLS.append((_name, _desc, _simple(_path), _props, _req))

BULK_WRITE = [
    ("hide_post", "Hide a post", "/api/hide", ["thing_id"]),
    ("unhide_post", "Unhide a post", "/api/unhide", ["thing_id"]),
    ("mark_nsfw", "Mark your post NSFW", "/api/marknsfw", ["thing_id"]),
    ("unmark_nsfw", "Remove NSFW mark", "/api/unmarknsfw", ["thing_id"]),
    ("mark_spoiler", "Mark your post as spoiler", "/api/spoiler", ["thing_id"]),
    ("unmark_spoiler", "Remove spoiler mark", "/api/unspoiler", ["thing_id"]),
    ("lock_post", "Lock your post (no new comments)", "/api/lock", ["thing_id"]),
    ("unlock_post", "Unlock your post", "/api/unlock", ["thing_id"]),
    ("enable_replies", "Enable inbox replies for a post", "/api/sendreplies", ["thing_id"]),
    ("follow_user", "Follow a user", "/api/friend", ["username"]),
    ("unfollow_user", "Unfollow a user", "/api/unfriend", ["username"]),
    ("create_multireddit", "Create a multireddit custom feed", "/api/multi/user/{username}/m/{name}", ["username", "name"]),
    ("delete_multireddit", "Delete a multireddit", "/api/multi/user/{username}/m/{name}", ["username", "name"]),
    ("ban_user", "Ban a user from your community (mod only)", "/r/{subreddit}/api/friend", ["subreddit", "username"]),
    ("unban_user", "Unban a user (mod only)", "/r/{subreddit}/api/unfriend", ["subreddit", "username"]),
    ("mute_user_mod", "Mute a user in modmail (mod only)", "/r/{subreddit}/api/friend", ["subreddit", "username"]),
    ("approve_user", "Approve a contributor (mod only)", "/r/{subreddit}/api/friend", ["subreddit", "username"]),
    ("set_user_flair", "Set user flair (mod only)", "/r/{subreddit}/api/flair", ["subreddit", "username"]),
    ("edit_wiki_page", "Edit a wiki page (mod/wiki access)", "/r/{subreddit}/api/wiki/edit", ["subreddit", "page", "content"]),
    ("update_preferences", "Update account preferences", "/api/v1/me/prefs", []),
    ("mark_message_read", "Mark one message read", "/api/read_message", ["thing_id"]),
    ("mark_message_unread", "Mark one message unread", "/api/unread_message", ["thing_id"]),
]
for _name, _desc, _path, _fields in BULK_WRITE:
    _props = {f: "string" for f in _fields}
    _props["user_confirmed"] = "bool"
    TOOLS.append((_name, _desc + " (user must confirm)", _simple(_path, write=True, confirm=True),
                  _props, _fields + ["user_confirmed"]))



TOOLS.append(("find_karma_opportunities",
              "LEGAL karma growth helper: find posts in the user's interest categories where a helpful "
              "comment fits, with a ready comment-draft guide. Drafts only — user approves each comment. "
              "Includes new-account ban warnings.",
              t_find_karma_opportunities,
              {"categories": "string", "limit": "int", "username": "string?"}, []))
TOOL_MAP.clear()
TOOL_MAP.update({name: fn for name, _, fn, _, _ in TOOLS})

ACCOUNT_TOOLS = [
    ("get_account_settings", "FULL account settings: display name, bio, avatar, email status, all preferences",
     t_get_account_settings, {}, []),
    ("update_display_name", "Change profile display name (username itself can NEVER change on Reddit)",
     t_update_display_name, {"display_name": "string", "user_confirmed": "bool"},
     ["display_name", "user_confirmed"]),
    ("update_bio", "Change profile bio/about text (max 200 chars)", t_update_bio,
     {"bio": "string", "user_confirmed": "bool"}, ["bio", "user_confirmed"]),
    ("update_avatar", "Change profile avatar image from URL", t_update_avatar,
     {"image_url": "string", "user_confirmed": "bool"}, ["image_url", "user_confirmed"]),
    ("set_privacy", "Privacy: hide_from_search, show_active_communities, public_votes, location recommendations",
     t_set_privacy, {"hide_from_search": "bool", "show_active_communities": "bool",
                     "public_votes": "bool", "show_location_based_recommendations": "bool",
                     "user_confirmed": "bool"}, ["user_confirmed"]),
    ("set_content_prefs", "Content: over_18, label_nsfw, video_autoplay, default_comment_sort, monitor_mentions...",
     t_set_content_prefs, {"over_18": "bool", "label_nsfw": "bool", "video_autoplay": "bool",
                           "default_comment_sort": "string", "monitor_mentions": "bool",
                           "user_confirmed": "bool"}, ["user_confirmed"]),
    ("set_notification_prefs", "Email/notification prefs: messages, replies, mentions, digests, unsubscribe all",
     t_set_notification_prefs, {"email_messages": "bool", "email_post_reply": "bool",
                                "email_comment_reply": "bool", "email_username_mention": "bool",
                                "email_digests": "bool", "email_unsubscribe_all": "bool",
                                "user_confirmed": "bool"}, ["user_confirmed"]),
    ("set_feed_prefs", "Feed: show flairs/avatars, hide_ads, min scores, comments per page",
     t_set_feed_prefs, {"show_link_flair": "bool", "show_user_flair": "bool", "show_avatars": "bool",
                        "hide_ads": "bool", "min_link_score": "int", "min_comment_score": "int",
                        "user_confirmed": "bool"}, ["user_confirmed"]),
    ("set_language_region", "Language and country/region settings", t_set_language_region,
     {"lang": "string", "country_code": "string", "user_confirmed": "bool"}, ["user_confirmed"]),
    ("manage_social_links", "Add/remove profile social links (twitter, instagram, youtube...)",
     t_manage_social_links, {"action": "add|remove", "type": "string", "url": "string?",
                             "user_confirmed": "bool"}, ["action", "type", "user_confirmed"]),
]
TOOLS.extend(ACCOUNT_TOOLS)
TOOL_MAP.clear()
TOOL_MAP.update({name: fn for name, _, fn, _, _ in TOOLS})




def tool_schemas():
    out = []
    for name, desc, _, props, required in TOOLS:
        properties = {}
        for k, v in props.items():
            typ = "integer" if v.startswith("int") else ("boolean" if v.startswith("bool") else "string")
            properties[k] = {"type": typ, "description": v}
        out.append({"name": name, "description": desc,
                    "inputSchema": {"type": "object", "properties": properties, "required": required}})
    return out


AGENT_INSTRUCTIONS = """You are using RedditGuard MCP. Follow these rules ALWAYS:
1. POSTING: call preview_post first. Show the preview + safety risk + community rules to the user.
   Post ONLY after the user clearly confirms, using the confirm_code. High risk = do not post, fix first.
2. NEW ACCOUNT: if account_warnings say Fragile/new/low-karma, warn the user clearly:
   promo posts or links can cause a permanent ban. Suggest helpful comments only.
3. COMMENTS/KARMA: use find_karma_opportunities to find posts in the user's categories.
   Draft helpful easy-English comments, show each draft, post only approved ones.
   Never auto-comment, never copy-paste the same comment, max 5-10 per day spaced out.
4. VOTES: only when the user asks for that exact post. Never vote to farm karma.
5. LANGUAGE: easy English only in posts/comments — short sentences, simple words.
6. RESEARCH: use research_topic / research_subreddit before writing anything.
7. DISCLOSURE: own product = write 'Disclosure: founder here.' No selling language, no links in early posts.
8. Explain every action to the user in simple words before and after doing it."""

PROMPTS = [
    ("safe_post", "Write and post safely: research, rules, preview, user confirm, post",
     "Research r/{subreddit} rules and top posts. Draft my post in easy English about: {topic}. "
     "Run preview_post, show me the preview with risk score and any account warnings. "
     "Post only after I confirm."),
    ("karma_growth", "Grow karma legally with helpful comments",
     "Check my account health. Find karma opportunities in my categories: {categories}. "
     "Draft helpful easy-English comments, show me each draft, post only the ones I approve."),
    ("research", "Deep Reddit research on a topic",
     "Research Reddit for: {topic}. Top posts, best communities, common problems, "
     "and what kind of post would do well there."),
    ("daily_check", "Daily Reddit check",
     "Show my inbox, karma breakdown, account health, and trending posts in my communities. "
     "Warn me if anything looks risky for my account."),
]


def _prompts_list():
    return [{"name": n, "description": d,
             "arguments": [{"name": a, "required": False}
                           for a in ("subreddit", "topic", "categories") if "{" + a + "}" in t]}
            for n, d, t in PROMPTS]

def handle(msg):
    method = msg.get("method", "")
    mid = msg.get("id")
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": mid, "result": {
            "protocolVersion": msg.get("params", {}).get("protocolVersion", "2024-11-05"),
            "capabilities": {"tools": {}, "prompts": {}, "resources": {}},
            "instructions": AGENT_INSTRUCTIONS,
            "serverInfo": {"name": "redditguard-mcp", "version": VERSION}}}
    if method in ("notifications/initialized", "notifications/cancelled"):
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}
    if method == "prompts/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"prompts": _prompts_list()}}
    if method == "prompts/get":
        params = msg.get("params", {})
        args = params.get("arguments", {}) or {}
        for n, d, t in PROMPTS:
            if n == params.get("name"):
                text = t
                for k, v in args.items():
                    text = text.replace("{" + k + "}", str(v))
                return {"jsonrpc": "2.0", "id": mid, "result": {
                    "description": d,
                    "messages": [{"role": "user", "content": {"type": "text", "text": text}}]}}
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": "Unknown prompt"}}
    if method == "resources/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"resources": [
            {"uri": "redditguard://agent-rules", "name": "Agent safety rules",
             "description": "Rules every agent must follow when using RedditGuard",
             "mimeType": "text/plain"}]}}
    if method == "resources/read":
        return {"jsonrpc": "2.0", "id": mid, "result": {"contents": [
            {"uri": "redditguard://agent-rules", "mimeType": "text/plain",
             "text": AGENT_INSTRUCTIONS}]}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": tool_schemas()}}
    if method == "tools/call":
        params = msg.get("params", {})
        name = params.get("name", "")
        args = params.get("arguments", {}) or {}
        if name not in TOOL_MAP:
            return {"jsonrpc": "2.0", "id": mid, "result": {
                "content": [{"type": "text", "text": f"Unknown tool: {name}"}], "isError": True}}
        try:
            result = TOOL_MAP[name](args)
            return {"jsonrpc": "2.0", "id": mid, "result": {
                "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False, indent=2)}],
                "isError": False}}
        except Exception as e:
            return {"jsonrpc": "2.0", "id": mid, "result": {
                "content": [{"type": "text", "text": f"Error: {e}"}], "isError": True}}
    if mid is not None:
        return {"jsonrpc": "2.0", "id": mid,
                "error": {"code": -32601, "message": f"Method not found: {method}"}}
    return None


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except Exception:
            continue
        resp = handle(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
