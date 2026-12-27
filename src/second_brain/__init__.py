"""Titrate Second Brain: notes on your own computer that your AI tools can find again."""


def __getattr__(name: str) -> str:
    # Looked up lazily: importlib.metadata costs over 100 ms, and the recall hook runs on every request.
    if name == "__version__":
        from importlib.metadata import PackageNotFoundError, version

        try:
            return version("titrate-second-brain")
        except PackageNotFoundError:
            return "0.0.0+unknown"
    raise AttributeError(name)
