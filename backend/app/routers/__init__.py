"""API routers. Each issue adds its own module here:

- ``health``: GET /health (#25)
- DEPENDENCY(#26): ``readings`` (latest, history, conditions) under /api
- DEPENDENCY(#27): ``game`` (players, sessions, guesses, leaderboard) under /api

Register new routers in ``app/main.py`` → ``create_app``.
"""
