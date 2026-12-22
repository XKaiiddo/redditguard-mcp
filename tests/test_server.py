import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class MCP:
    def __init__(self):
        env = dict(os.environ, REDDIT_CLIENT_ID="x", REDDIT_CLIENT_SECRET="y",
                   REDDIT_USERNAME="u", REDDIT_PASSWORD="p")
        self.p = subprocess.Popen([sys.executable, os.path.join(ROOT, "server.py")],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  text=True, env=env)
        self.i = 0

    def call(self, method, params=None):
        self.i += 1
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.i,
                                       "method": method, "params": params or {}}) + "\n")
        self.p.stdin.flush()
        return json.loads(self.p.stdout.readline())

    def tool(self, name, args):
        r = self.call("tools/call", {"name": name, "arguments": args})
        return r["result"]["content"][0]["text"]


def test_initialize_and_tools():
    m = MCP()
    info = m.call("initialize")["result"]["serverInfo"]
    assert info["name"] == "redditguard-mcp"
    tools = m.call("tools/list")["result"]["tools"]
    assert len(tools) >= 45
    names = {t["name"] for t in tools}
    for required in ("preview_post", "create_post", "research_topic",
                     "check_post_safety", "analyze_account_health"):
        assert required in names


def test_confirm_gate_blocks_unconfirmed_post():
    m = MCP()
    out = m.tool("create_post", {"subreddit": "test", "title": "hi", "text": "hello"})
    assert "Confirmation gate" in out


def test_safety_flags_spam_post():
    m = MCP()
    out = json.loads(m.tool("check_post_safety", {
        "subreddit": "SaaS", "title": "Buy now, discount coupon!",
        "text": "Check my product at example.com", "is_own_product": True,
        "account_karma": 3, "account_age_days": 10}))
    assert out["risk"] == "High"


def test_vote_requires_user_confirm():
    m = MCP()
    out = m.tool("vote", {"thing_id": "t3_x", "direction": 1})
    assert "explicit user instruction" in out
