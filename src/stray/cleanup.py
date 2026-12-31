"""stray clean: what in the temp folder has not been touched for days, and deleting it."""
import os
import re
import secrets
import stat

from stray import win


def is_temp(folder):
    """Whether this can only be a temp folder. TEMP can be set to anything, and what is in it gets deleted."""
    folder = os.path.realpath(folder)
    home = os.path.realpath(os.path.expanduser("~"))
    parts = [p.lower() for p in folder.split(os.sep)]
    return os.path.isdir(folder) and bool({"temp", "tmp"} & set(parts[1:])) and \
        not os.path.normcase(home + os.sep).startswith(os.path.normcase(folder + os.sep))


def measure(path):
    """Size of a file or folder, and the last time anything in it was made or changed. Never follows links.

    The creation time counts too: a file unpacked today can carry a modification time from years ago.
    An OSError means that some of it could not be read, so its age is not known.
    """
    info = os.lstat(path)
    newest = max(info.st_mtime, info.st_birthtime, win.change_time(path))
    if not stat.S_ISDIR(info.st_mode):
        return info.st_size, newest
    total, folders = 0, [path]
    while folders:
        with os.scandir(folders.pop()) as entries:
            for entry in entries:
                info = entry.stat(follow_symlinks=False)
                newest = max(newest, info.st_mtime, info.st_birthtime)
                if entry.is_symlink() or entry.is_junction():
                    continue
                if entry.is_dir(follow_symlinks=False):
                    folders.append(entry.path)
                else:
                    total += info.st_size
    return total, newest


def plan(folder, before, wanted=lambda name: True):
    """The entries of a folder untouched since a moment, and how many were left alone, by reason."""
    old, skipped = [], {"newer": 0, "link": 0, "unreadable": 0}
    with os.scandir(folder) as entries:
        for entry in entries:
            if not wanted(entry.name):
                continue
            if entry.is_symlink() or entry.is_junction():
                skipped["link"] += 1
                continue
            try:
                made = os.lstat(entry.path)
                size, newest = measure(entry.path)
            except OSError:
                skipped["unreadable"] += 1
                continue
            if newest >= before:
                skipped["newer"] += 1
            else:
                old.append({"name": entry.name, "path": entry.path, "bytes": size, "newest": newest, "made": made})
    return old, skipped


def remove(item, before):
    """Delete one planned entry, whole or not at all. Returns None, or why it is still there."""
    path = item["path"]
    # Windows does not rename a folder while a program has anything in it open.
    aside = os.path.join(os.path.dirname(path), ".stray-" + secrets.token_hex(6))
    try:
        if not os.path.samestat(os.lstat(path), item["made"]) or measure(path)[1] >= before:
            return "changed"
        os.rename(path, aside)
    except FileNotFoundError:
        return "gone"
    except OSError:
        return "in use"
    try:
        win.delete(aside, item["made"])
        return None
    except (OSError, RecursionError):
        try:
            os.rename(aside, path)
        except OSError:
            pass
        return "in use"


def is_run_dir(name):
    return bool(re.fullmatch(r"[0-9a-f]{6}", name))
