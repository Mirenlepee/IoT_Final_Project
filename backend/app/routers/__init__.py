"""API routers. Each issue adds its own module here:

- ``health``: GET /health (#25)
- ``readings``: latest, history and conditions under /api (#26)
- ``game``: sessions, guesses and leaderboard under /api (#27, docs/api-contract.md)
- ``spots``: play spots with their conditions and best score, for the map (#34)

Register new routers in ``app/main.py`` → ``create_app``.
"""
