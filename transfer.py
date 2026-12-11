import filecmp
import os
import shutil
from pathlib import Path, PureWindowsPath

from .path_logic import compute_preserved_subpath


def destination_root(project, folder):
    name = folder.strip()
    path = Path(name.replace("\\", "/"))
    if not path.parts or path.is_absolute() or PureWindowsPath(name).drive or ".." in path.parts:
        raise ValueError("Choose a folder relative to the saved .blend")
    root = project / path
    check_destination(project, root)
    return root


def check_destination(root, destination):
    for path in (destination, *destination.parents):
        if path == root:
            break
        if path.is_symlink():
            raise OSError(f"Destination points through a symbolic link: {path}")


def same_contents(media, destination):
    if destination.is_symlink() or not destination.is_file():
        return False
    if media.packed is None:
        return filecmp.cmp(media.path, destination, shallow=False)
    return destination.read_bytes() == media.packed.data


def choose_destination(resource, root):
    first = resource.files[0]
    if not resource.grouped:
        source = first.path
        base = source if source.is_relative_to(root) else root / compute_preserved_subpath(source)
        target = base
        index = 0
        while target.exists() or target.is_symlink():
            check_destination(root.parent, target)
            if same_contents(first, target):
                break
            index += 1
            target = base.with_name(f"{base.stem}_{index:03d}{base.suffix}")
        return target, [target]

    parent = first.path.parent
    if all(media.packed is None and media.path.parent == parent for media in resource.files):
        if parent.is_relative_to(root):
            target = parent if resource.attribute == "directory" else parent / resource.path.name
            return target, [media.path for media in resource.files]

    # A group keeps its original filenames. Resolve conflicts by giving the
    # entire sequence, strip or tile set a different directory.
    base = root / compute_preserved_subpath(first.path).parent
    if base.name != first.path.stem:
        base /= first.path.stem
    directory = base
    index = 0
    names = {os.path.normcase(media.path.name) for media in resource.files}
    while directory.exists() or directory.is_symlink():
        check_destination(root.parent, directory)
        if directory.is_dir():
            existing = {os.path.normcase(entry.name) for entry in directory.iterdir()}
            if existing <= names and all(
                same_contents(media, directory / media.path.name)
                for media in resource.files
                if os.path.normcase(media.path.name) in existing
            ):
                break
        index += 1
        directory = base.with_name(f"{base.name}_{index:03d}")

    target = directory if resource.attribute == "directory" else directory / resource.path.name
    return target, [directory / media.path.name for media in resource.files]


def copy_media(media, destination, root):
    check_destination(root.parent, destination)
    if destination.exists():
        if same_contents(media, destination):
            return False
        raise FileExistsError(f"Destination changed during collection: {destination}")

    destination.parent.mkdir(parents=True, exist_ok=True)
    output = destination.open("xb")
    try:
        with output:
            if media.packed is not None:
                output.write(media.packed.data)
            else:
                with media.path.open("rb") as source:
                    shutil.copyfileobj(source, output)
        if media.packed is None:
            shutil.copystat(media.path, destination)
    except BaseException:
        destination.unlink(missing_ok=True)
        raise
    return True


def file_signature(path):
    stat = path.lstat()
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns
