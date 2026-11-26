import os
import shutil
from pathlib import Path

from app.core.errors import InvalidInputError


def contained_path(root: Path, *parts: str) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    resolved_root = root.resolve()
    candidate = root.joinpath(*parts)
    resolved_candidate = candidate.resolve()
    if resolved_candidate == resolved_root or not resolved_candidate.is_relative_to(resolved_root):
        raise InvalidInputError("storage path is invalid")
    return candidate


def remove_file(root: Path, path: Path) -> None:
    resolved_root = root.resolve()
    parent = path.parent.resolve()
    if parent != resolved_root and not parent.is_relative_to(resolved_root):
        raise InvalidInputError("storage path is invalid")
    if path.is_symlink():
        path.unlink()
    elif path.is_file():
        resolved = path.resolve()
        if resolved != resolved_root and resolved.is_relative_to(resolved_root):
            path.unlink()


def remove_tree(root: Path, directory: Path) -> None:
    resolved_root = root.resolve()
    parent = directory.parent.resolve()
    if parent != resolved_root and not parent.is_relative_to(resolved_root):
        raise InvalidInputError("storage path is invalid")
    if directory.is_symlink():
        directory.unlink()
    elif directory.is_dir():
        for current, dirnames, filenames in os.walk(directory, topdown=False, followlinks=False):
            current_path = Path(current)
            for filename in filenames:
                remove_file(root, current_path / filename)
            for dirname in dirnames:
                child = current_path / dirname
                if child.is_symlink():
                    child.unlink()
                elif child.is_dir():
                    child.rmdir()
        shutil.rmtree(directory)
