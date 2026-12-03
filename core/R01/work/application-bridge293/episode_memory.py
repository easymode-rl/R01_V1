def memory_file(directory):
    """Prefer the current name while reopening existing legacy profiles in place."""
    current = directory / "R01.rbb"
    legacy = directory / "Daemon.rbb"
    return legacy if not current.exists() and legacy.exists() else current
