"""API routers. Each issue adds its own module here:

- ``health``: GET /health (#25)
- ``readings``: latest, history and conditions under /api (#26)
- DEPENDENCY(#27): ``game`` (players, sessions, guesses, leaderboard) under /api

Register new routers in ``app/main.py`` → ``create_app``.
"""
