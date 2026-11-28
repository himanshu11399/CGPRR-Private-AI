import os

# Unit tests must be fast and offline: use the hashing embedder, not the neural model.
os.environ.setdefault("CGPRR_EMBEDDER", "hash")
