# Contributing

Thanks for helping make RedditGuard better.

- Keep it **zero-dependency** (Python standard library only).
- Keep the **safety gates strict**: no write action without user confirmation,
  no auto-vote / karma-farming features, ever.
- Add a test in `tests/test_server.py` for new tools.
- Run tests before opening a PR: `python3 -m pytest tests/ -q`
