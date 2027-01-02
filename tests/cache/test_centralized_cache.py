"""
Tests for the centralized cache directory system.
"""

import importlib
import os
import tempfile
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from notte_core import cache as cache_module
from notte_core.cache import (
    CacheDirectory,
    ensure_cache_directory,
    get_cache_root,
)


@pytest.fixture(autouse=True)
def reset_cache_root():
    """get_cache_root() memoises its result in module globals. Tests that force the
    temp fallback (patched HOME / _is_writable) must not leak that choice into the
    next test on the same xdist worker, so reset the memo around every test."""
    with cache_module._cache_lock:  # pyright: ignore[reportPrivateUsage]
        cache_module._cache_root = None  # pyright: ignore[reportPrivateUsage]
    yield
    with cache_module._cache_lock:  # pyright: ignore[reportPrivateUsage]
        cache_module._cache_root = None  # pyright: ignore[reportPrivateUsage]


class TestCacheRoot:
    """Tests for cache root directory creation and fallback."""

    def test_cache_root_in_home_directory(self):
        """Test that cache root is created in home directory when writable."""
        cache_root = get_cache_root()

        # Should be in home directory
        assert cache_root.exists()
        assert cache_root.is_dir()
        assert str(cache_root).startswith(str(Path.home()))
        assert ".notte" in str(cache_root)
        assert ".cache" in str(cache_root)

    def test_cache_root_is_writable(self):
        """Test that cache root directory is writable."""
        cache_root = get_cache_root()

        # Try writing a test file
        test_file = cache_root / "test_write.txt"
        _ = test_file.write_text("test")
        assert test_file.exists()
        assert test_file.read_text() == "test"

        # Clean up
        test_file.unlink()

    def test_cache_root_caching(self):
        """Test that cache root is cached after first call."""
        # Force recheck
        root1 = get_cache_root(force_recheck=True)
        root2 = get_cache_root()

        assert root1 == root2

    @patch.dict(os.environ, {"HOME": "/nonexistent/home"})
    @patch("notte_core.cache._is_writable")
    def test_cache_fallback_to_temp(self, mock_is_writable: Any) -> None:
        """Test fallback to temp directory when home is not writable."""

        # Mock home directory as not writable, temp as writable
        def mock_writable(path: Path) -> bool:
            return tempfile.gettempdir() in str(path)

        mock_is_writable.side_effect = mock_writable

        # Force recheck to trigger fallback logic
        cache_root = get_cache_root(force_recheck=True)

        # Should fall back to temp directory with consistent structure
        assert tempfile.gettempdir() in str(cache_root)
        assert ".notte" in str(cache_root)
        assert ".cache" in str(cache_root)


class TestSubdirectories:
    """Tests for cache subdirectory creation."""

    def test_ensure_telemetry_directory(self):
        """Test creation of telemetry subdirectory."""
        telemetry_dir = ensure_cache_directory(CacheDirectory.TELEMETRY)

        assert telemetry_dir.exists()
        assert telemetry_dir.is_dir()
        assert telemetry_dir.name == "telemetry"

    def test_ensure_traces_directory(self):
        """Test creation of traces subdirectory."""
        traces_dir = ensure_cache_directory(CacheDirectory.TRACES)

        assert traces_dir.exists()
        assert traces_dir.is_dir()
        assert traces_dir.name == "traces"

    def test_ensure_profiling_directory(self):
        """Test creation of profiling subdirectory."""
        profiling_dir = ensure_cache_directory(CacheDirectory.PROFILING)

        assert profiling_dir.exists()
        assert profiling_dir.is_dir()
        assert profiling_dir.name == "profiling"

    def test_ensure_files_directory(self):
        """Test creation of files subdirectory."""
        files_dir = ensure_cache_directory(CacheDirectory.FILES)

        assert files_dir.exists()
        assert files_dir.is_dir()
        assert files_dir.name == "files"

    def test_ensure_custom_subdirectory(self):
        """Test creation of custom subdirectory."""
        custom_dir = ensure_cache_directory("custom_subdir")

        assert custom_dir.exists()
        assert custom_dir.is_dir()
        assert custom_dir.name == "custom_subdir"

    def test_ensure_root_directory_only(self):
        """Test getting root directory without subdirectory."""
        root_dir = ensure_cache_directory(None)

        assert root_dir.exists()
        assert root_dir.is_dir()
        assert ".cache" in str(root_dir)

    def test_subdirectories_are_writable(self):
        """Test that all subdirectories are writable."""
        for subdir in CacheDirectory:
            cache_dir = ensure_cache_directory(subdir)

            # Try writing a test file
            test_file = cache_dir / "test_write.txt"
            _ = test_file.write_text("test")
            assert test_file.exists()

            # Clean up
            test_file.unlink()


class TestEnvironmentVariables:
    """Tests for environment variable overrides."""

    def test_xdg_cache_home_override(self):
        """Test XDG_CACHE_HOME override for telemetry."""
        with tempfile.TemporaryDirectory() as tmpdir:
            with patch.dict(os.environ, {"XDG_CACHE_HOME": tmpdir}):
                # Import telemetry without creating directories yet
                # Force reload to pick up new env var
                from notte_core import telemetry

                _ = importlib.reload(telemetry)

                # Check that telemetry uses XDG_CACHE_HOME
                telemetry_dir, _, _ = telemetry._telemetry_paths()  # pyright: ignore[reportPrivateUsage]
                assert telemetry_dir == Path(tmpdir) / "notte" / ".cache" / "telemetry"

    def test_notte_cache_dir_override(self):
        """Test NOTTE_CACHE_DIR override for file storage."""
        with tempfile.TemporaryDirectory() as tmpdir:
            with patch.dict(os.environ, {"NOTTE_CACHE_DIR": tmpdir}):
                # Import files module to trigger directory creation
                # Force reload to pick up new env var
                from notte_sdk.endpoints import files

                _ = importlib.reload(files)

                # Check that files uses NOTTE_CACHE_DIR
                assert tmpdir == str(files.NOTTE_CACHE_DIR)


class TestIntegration:
    """Integration tests for the cache system."""

    def test_telemetry_uses_cache(self):
        """Test that telemetry module uses centralized cache."""
        # Force module reload to pick up current cache state
        from notte_core import telemetry

        _ = importlib.reload(telemetry)

        # Check that telemetry files are under cache root or in XDG override
        # The path should contain .notte and .cache somewhere in it
        telemetry_dir, _, _ = telemetry._telemetry_paths()  # pyright: ignore[reportPrivateUsage]
        telemetry_path = str(telemetry_dir)
        xdg_override = os.getenv("XDG_CACHE_HOME")

        assert ".notte" in telemetry_path or (xdg_override is not None and xdg_override in telemetry_path)
        assert ".cache" in telemetry_path or (xdg_override is not None and xdg_override in telemetry_path)

    def test_files_uses_cache(self):
        """Test that files module uses centralized cache."""
        # Force module reload to pick up current cache state
        from notte_sdk.endpoints import files

        _ = importlib.reload(files)

        # Only check if not overridden
        if not os.getenv("NOTTE_CACHE_DIR"):
            files_path = str(files.NOTTE_CACHE_DIR)
            assert ".notte" in files_path
            assert ".cache" in files_path

    def test_profiling_uses_cache(self):
        """Test that profiling module uses centralized cache for default outputs."""
        from notte_core.profiling import profiler

        if not profiler.enable:
            pytest.skip("Profiling not enabled")

        cache_root = get_cache_root()
        profiling_dir = ensure_cache_directory(CacheDirectory.PROFILING)

        # The profiling dir should be under cache root
        assert str(cache_root) in str(profiling_dir)

    def test_concurrent_cache_creation(self):
        """Test that concurrent cache directory creation doesn't fail."""
        import concurrent.futures

        def create_cache():
            return ensure_cache_directory(CacheDirectory.TELEMETRY)

        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
            futures = [executor.submit(create_cache) for _ in range(10)]
            results = [f.result() for f in futures]

        # All should return the same directory
        assert len(set(results)) == 1
        assert results[0].exists()


class TestPermissions:
    """Tests for cache directory permissions."""

    def test_cache_directories_have_correct_permissions(self):
        """Test that cache directories are created with appropriate permissions."""
        cache_root = get_cache_root()

        # Root should be readable and writable
        assert os.access(cache_root, os.R_OK)
        assert os.access(cache_root, os.W_OK)
        assert os.access(cache_root, os.X_OK)

        # Subdirectories should also be accessible
        for subdir in CacheDirectory:
            cache_dir = ensure_cache_directory(subdir)
            assert os.access(cache_dir, os.R_OK)
            assert os.access(cache_dir, os.W_OK)
            assert os.access(cache_dir, os.X_OK)


@pytest.mark.skipif(os.name != "posix", reason="Windows gives each user their own temp directory")
class TestTempCachePrivacy:
    """The temp fallback is shared with other local users, who can create its path first."""

    @pytest.fixture
    def temp(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
        shared = tmp_path / "shared-tmp"
        shared.mkdir()
        monkeypatch.setattr(tempfile, "tempdir", str(shared))
        # The home directory is not writable, so the cache falls back to the temp directory.
        monkeypatch.setattr(cache_module, "_is_writable", lambda path: False)
        return shared

    @staticmethod
    def planned(temp: Path) -> Path:
        return temp / f".notte-{os.geteuid()}" / ".cache"

    @staticmethod
    def assert_private_fresh_directory(root: Path, temp: Path) -> None:
        assert root.parent == temp
        assert root.name.startswith(".notte-cache-")
        info = os.lstat(root)
        assert not root.is_symlink()
        assert info.st_uid == os.geteuid()
        assert info.st_mode & 0o777 == 0o700

    def test_fresh_path_is_private(self, temp: Path) -> None:
        root = get_cache_root(force_recheck=True)
        assert root == self.planned(temp)
        for directory in (root.parent, root):
            assert not directory.is_symlink()
            assert os.lstat(directory).st_mode & 0o777 == 0o700
        assert get_cache_root(force_recheck=True) == root

    def test_owner_access_restored_under_strict_umask(self, temp: Path) -> None:
        previous = os.umask(0o777)
        try:
            root = get_cache_root(force_recheck=True)
        finally:
            _ = os.umask(previous)
        assert root == self.planned(temp)
        assert os.lstat(root.parent).st_mode & 0o777 == 0o700
        assert os.lstat(root).st_mode & 0o777 == 0o700

    @pytest.mark.parametrize("component", ["top", "leaf"])
    def test_planted_symlink_is_not_followed(self, temp: Path, tmp_path: Path, component: str) -> None:
        target = tmp_path / "victim-folder"
        target.mkdir(mode=0o700)
        _ = (target / "report.txt").write_text("keep")
        planned = self.planned(temp)
        if component == "top":
            planned.parent.symlink_to(target)
        else:
            planned.parent.mkdir(mode=0o700)
            planned.symlink_to(target)

        root = get_cache_root(force_recheck=True)
        files = ensure_cache_directory(CacheDirectory.FILES)

        self.assert_private_fresh_directory(root, temp)
        assert files.parent == root
        assert sorted(p.name for p in target.iterdir()) == ["report.txt"]
        assert (target / "report.txt").read_text() == "keep"

    def test_new_directory_keeps_owner_access_under_strict_umask(self, temp: Path) -> None:
        _ = self.planned(temp).parent.write_text("not a folder")
        previous = os.umask(0o777)
        try:
            root = get_cache_root(force_recheck=True)
        finally:
            _ = os.umask(previous)

        self.assert_private_fresh_directory(root, temp)

    @pytest.mark.parametrize("planted", [".notte", ".notte/.cache/{user}", ".notte-cache-fallback"])
    def test_earlier_predictable_paths_are_not_followed(self, temp: Path, tmp_path: Path, planted: str) -> None:
        target = tmp_path / "victim-folder"
        target.mkdir(mode=0o700)
        link = temp / planted.format(user=cache_module._get_username())  # pyright: ignore[reportPrivateUsage]
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(target)

        root = get_cache_root(force_recheck=True)
        _ = (ensure_cache_directory(CacheDirectory.FILES) / "report.txt").write_text("cached")

        assert not str(root.resolve()).startswith(str(target.resolve()))
        assert list(target.iterdir()) == []

    @pytest.mark.parametrize("mode", [0o777, 0o1777, 0o755, 0o750])
    @pytest.mark.parametrize("component", ["top", "leaf"])
    def test_directory_open_to_others_is_refused(self, temp: Path, mode: int, component: str) -> None:
        planned = self.planned(temp)
        planted = planned.parent if component == "top" else planned
        planned.parent.mkdir(mode=0o700)
        if component == "leaf":
            planned.mkdir()
        planted.chmod(mode)

        root = get_cache_root(force_recheck=True)

        self.assert_private_fresh_directory(root, temp)
        assert os.lstat(planted).st_mode & 0o7777 == mode

    def test_directory_of_another_user_is_refused(self, temp: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        # Act as another user id: the folder made here then belongs to someone else.
        other = os.geteuid() + 1
        planned = temp / f".notte-{other}" / ".cache"
        planned.mkdir(parents=True, mode=0o700)
        planned.parent.chmod(0o700)
        monkeypatch.setattr(os, "geteuid", lambda: other)

        root = get_cache_root(force_recheck=True)

        assert root.parent == temp
        assert root.name.startswith(".notte-cache-")
        assert root != planned

    def test_planted_file_is_refused(self, temp: Path) -> None:
        planned = self.planned(temp)
        _ = planned.parent.write_text("not a folder")

        root = get_cache_root(force_recheck=True)

        self.assert_private_fresh_directory(root, temp)


@pytest.mark.skipif(os.name != "posix", reason="Windows has no world-writable home folders to check")
def test_world_writable_home_uses_private_temp_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    shared_home = tmp_path / "shared-home"
    shared_home.mkdir()
    shared_home.chmod(0o1777)
    target = tmp_path / "victim-folder"
    target.mkdir(mode=0o700)
    (shared_home / ".notte").symlink_to(target)
    temp = tmp_path / "shared-tmp"
    temp.mkdir()
    monkeypatch.setenv("HOME", str(shared_home))
    monkeypatch.setattr(tempfile, "tempdir", str(temp))

    root = get_cache_root(force_recheck=True)

    assert root == temp / f".notte-{os.geteuid()}" / ".cache"
    assert list(target.iterdir()) == []


def test_temp_cache_failure_uses_new_directory_on_windows(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    temp = tmp_path / "temp"
    temp.mkdir()
    _ = (temp / ".notte").write_text("not a folder")
    monkeypatch.setattr(tempfile, "tempdir", str(temp))
    monkeypatch.setattr(cache_module, "_get_username", lambda: "someone")
    monkeypatch.setattr(cache_module, "_POSIX", False)

    root = cache_module._temp_cache_root()  # pyright: ignore[reportPrivateUsage]

    assert root.parent == temp
    assert root.name.startswith(".notte-cache-")
