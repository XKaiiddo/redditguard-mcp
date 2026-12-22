"""Use RedditGuard MCP inside your OWN custom Python agent.

Zero dependencies: talks MCP JSON-RPC over stdio to server.py.
Plug the `tools` list + `call_tool` into any LLM agent framework
(LangChain, CrewAI, AutoGen, or your own loop).
"""
import json
import os
import subprocess
import sys

SERVER = os.path.join(os.path.dirname(__file__), "..", "server.py")


class RedditGuard:
    def __init__(self):
        env = dict(os.environ)  # REDDIT_CLIENT_ID / SECRET / USERNAME / PASSWORD
        self.proc = subprocess.Popen(
            [sys.executable, SERVER], stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, text=True, env=env)
        self._id = 0
        init = self._rpc("initialize", {"protocolVersion": "2024-11-05"})
        self.instructions = init["instructions"]  # agent safety rules, built in
        self.tools = self._rpc("tools/list")["tools"]  # 118 tools, JSON schemas

    def _rpc(self, method, params=None):
        self._id += 1
        self.proc.stdin.write(json.dumps(
            {"jsonrpc": "2.0", "id": self._id, "method": method,
             "params": params or {}}) + "\n")
        self.proc.stdin.flush()
        return json.loads(self.proc.stdout.readline())["result"]

    def call_tool(self, name, arguments):
        result = self._rpc("tools/call", {"name": name, "arguments": arguments})
        return result["content"][0]["text"]


if __name__ == "__main__":
    rg = RedditGuard()
    print(f"{len(rg.tools)} tools ready")
    # Example: safety-check a draft post (works offline, no credentials needed)
    print(rg.call_tool("check_post_safety", {
        "subreddit": "SideProject",
        "title": "What I learned building my first tool",
        "text": "I built a small tool. It took two weeks. The main lesson was "
                "simple. Start small. Talk to users. Fix one problem at a time. "
                "Disclosure: founder here.",
        "is_own_product": True, "account_karma": 120, "account_age_days": 90}))
