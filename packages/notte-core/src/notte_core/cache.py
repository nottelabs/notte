"""
Cache directory management for Notte.

Provides centralized cache directory handling with fallback to temp directory
when home directory is not writable.
"""

import getpass
import os
import stat
import tempfile
import threading
from enum import Enum
from pathlib import Path

from notte_core.logging import logger


class CacheDirectory(str, Enum):
    """Subdirectories within the Notte cache."""

    TELEMETRY = "telemetry"
    TRACES = "traces"
    PROFILING = "profiling"
    FILES = "files"


# Global cache to avoid repeated filesystem checks
_cache_root: Path | None = None
_cache_lock = threading.Lock()  # Thread-safe access to global state

# Linux and macOS share the temp directory between users and have owner ids to check.
_POSIX = os.name == "posix"


def _get_username() -> str:
    """Get the current username for temp directory isolation.

    Uses getpass.getuser() which tries multiple methods including:
    - Environment variables (LOGNAME, USER, LNAME, USERNAME)
    - pwd.getpwuid() on Unix systems
    - win32api on Windows

    Fallback to "unknown" only as last resort if all methods fail.
    """
    try:
        return getpass.getuser()
    except Exception:
        # Last resort fallback - should rarely happen
        # Even in this case, we try environment variables first
        return os.getenv("USER") or os.getenv("USERNAME") or "unknown"


def _is_writable(path: Path) -> bool:
    """Test if a directory path is writable."""
    try:
        # Try to create the directory if it doesn't exist
        path.mkdir(parents=True, exist_ok=True)

        # Test write permissions with a temporary file
        test_file = path / ".notte_write_test"
        _ = test_file.write_text("test")
        test_file.unlink()
        return True
    except (OSError, PermissionError):
        return False


def _is_shared_home(home: Path) -> bool:
    """Whether the home directory is a folder anyone can write to, such as `HOME=/tmp`.

    Another user could then create `.notte` there first, so the cache uses the private temp
    fallback instead.
    """
    if not _POSIX:
        return False
    try:
        return bool(home.stat().st_mode & stat.S_IWOTH)
    except OSError:
        return False


def get_cache_root(force_recheck: bool = False) -> Path:
    """
    Get the root cache directory for Notte.

    Tries to create ~/.notte/.cache/ first, falls back to a private directory in the temp
    directory if not writable.
    The result is cached to avoid repeated filesystem checks.

    This function is thread-safe and can be called concurrently from multiple threads.

    Args:
        force_recheck: Force re-checking cache location even if already determined

    Returns:
        Path to the root cache directory
    """
    global _cache_root

    # Thread-safe access to global cache state
    with _cache_lock:
        # Return cached result if available
        if _cache_root is not None and not force_recheck:
            return _cache_root

        # Try home directory first
        home_cache = Path.home() / ".notte" / ".cache"

        if not _is_shared_home(home_cache.parent.parent) and _is_writable(home_cache):
            _cache_root = home_cache
            logger.debug(f"Using cache directory: {_cache_root}")
            return _cache_root

        # Fallback to temp directory with user isolation
        _cache_root = _temp_cache_root()
        logger.warning(
            (
                f"Home directory not writable, using temp cache: {_cache_root}. "
                "Note: This cache may be cleared by the system."
            )
        )
        return _cache_root


def _temp_cache_root() -> Path:
    """A cache directory in the temp directory that no other local user can control.

    The temp directory is shared on Linux and macOS, so another user can create the cache's
    predictable path first: as a symlink to another of the victim's folders, as a folder they own,
    or as one anyone can write to. The path is used only when every folder of it below the temp
    directory is a real folder of the current user that nobody else can write to or list;
    otherwise the cache goes to a new folder with a random name instead. Windows gives each user
    their own temp directory and has no owner ids to check.
    """
    temp = Path(tempfile.gettempdir())
    if not _POSIX:
        temp_cache = temp / ".notte" / ".cache" / _get_username()
        try:
            temp_cache.mkdir(parents=True, exist_ok=True)
            return temp_cache
        except OSError as e:
            fallback = _new_private_directory()
            logger.error(
                f"Could not create the temp cache directory {temp_cache}: {e}. Using new directory: {fallback}"
            )
            return fallback

    # One top folder per user id: a shared `.notte` folder would belong to whoever made it first.
    top = temp / f".notte-{os.geteuid()}"
    temp_cache = top / ".cache"
    try:
        _ensure_private_directory(top)
        _ensure_private_directory(temp_cache)
        return temp_cache
    except OSError as e:
        fallback = _new_private_directory()
        logger.error(f"Could not use the temp cache directory {temp_cache}: {e}. Using new directory: {fallback}")
        return fallback


def _new_private_directory() -> Path:
    """A new folder with a random name in the temp directory, only the current user can use."""
    path = Path(tempfile.mkdtemp(prefix=".notte-cache-"))
    # mkdtemp's 0700 went through the umask, which may have dropped the owner's own access.
    path.chmod(0o700)
    return path


def _ensure_private_directory(path: Path) -> None:
    """Create `path` with mode 0700, or accept it only if it is already the current user's private folder.

    The check runs after the mkdir, on the path itself (lstat, no symlink followed), so it sees
    whatever is there, even one planted between a check and the mkdir. Once it passes, nobody
    else can remove or replace the folder: the sticky temp directory and the folder's own mode
    keep them out.
    """
    try:
        path.mkdir(mode=0o700)
    except FileExistsError:
        pass
    info = os.lstat(path)
    if not stat.S_ISDIR(info.st_mode):
        raise OSError(f"{path} is not a directory")
    if info.st_uid != os.geteuid():
        raise OSError(f"{path} belongs to another user")
    if stat.S_IMODE(info.st_mode) & 0o077:
        raise OSError(f"{path} is open to other users (mode {stat.S_IMODE(info.st_mode):o})")
    # The 0700 above went through the umask, which may have dropped the owner's own access.
    path.chmod(0o700)


def ensure_cache_directory(subdir: CacheDirectory | str | None = None) -> Path:
    """
    Ensure a cache directory exists and return its path.

    Creates the directory if it doesn't exist. If a subdirectory name is provided,
    creates it under the cache root.

    Args:
        subdir: Optional subdirectory name (e.g., "telemetry", "traces")

    Returns:
        Path to the cache directory or subdirectory

    Examples:
        >>> ensure_cache_directory()  # Returns ~/.notte/.cache/
        >>> ensure_cache_directory(CacheDirectory.TELEMETRY)  # Returns ~/.notte/.cache/telemetry/
        >>> ensure_cache_directory("traces")  # Returns ~/.notte/.cache/traces/
    """
    root = get_cache_root()

    if subdir is None:
        return root

    # Convert enum to string if needed
    subdir_name = subdir.value if isinstance(subdir, CacheDirectory) else subdir
    cache_path = root / subdir_name

    try:
        cache_path.mkdir(parents=True, exist_ok=True)
        logger.debug(f"Ensured cache directory: {cache_path}")
    except (OSError, PermissionError) as e:
        logger.error(f"Failed to create cache subdirectory {cache_path}: {e}")
        raise

    return cache_path
