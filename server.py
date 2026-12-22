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

VERSION = "3.0.0"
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
    return {"preview": {"subreddit": "r/" + a["subreddit"], "title": a["title"],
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


def handle(msg):
    method = msg.get("method", "")
    mid = msg.get("id")
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": mid, "result": {
            "protocolVersion": msg.get("params", {}).get("protocolVersion", "2024-11-05"),
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "redditguard-mcp", "version": VERSION}}}
    if method in ("notifications/initialized", "notifications/cancelled"):
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}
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
