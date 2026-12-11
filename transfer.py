import filecmp
import os
import shutil
from collections import defaultdict
from pathlib import Path, PureWindowsPath


def destination_root(project, folder):
    name = folder.strip()
    path = Path(name.replace("\\", "/"))
    if not path.parts or path.is_absolute() or PureWindowsPath(name).drive or ".." in path.parts:
        raise ValueError("Choose a folder relative to the saved .blend")
    root = project / path
    check_destination(project, root)
    return root


def check_destination(project, destination):
    for path in (destination, *destination.parents):
        if path == project:
            break
        if path.is_symlink():
            raise OSError(f"Destination points through a symbolic link: {path}")


def same_contents(media, destination):
    if destination.is_symlink() or not destination.is_file():
        return False
    if media.packed is None:
        return filecmp.cmp(media.path, destination, shallow=False)
    return destination.read_bytes() == media.packed.data


def group_prefix(index):
    # Use only letters so an unnumbered sequence never acquires a frame number.
    letters = ""
    while index:
        index, digit = divmod(index - 1, 26)
        letters = chr(ord("a") + digit) + letters
    return letters + "_" if letters else ""


class DestinationPlanner:
    def __init__(self, project, root, folders, max_path_length):
        self.project = project
        self.root = root
        self.folders = folders
        self.max_path_length = max_path_length
        self.patterns = defaultdict(list)

    def choose(self, resource):
        first = resource.files[0]
        parts = self.folders[first.path].parts
        index = 0
        while True:
            if resource.grouped:
                prefix = group_prefix(index)
                filenames = [prefix + media.path.name for media in resource.files]
                relink_name = prefix + resource.path.name if resource.attribute != "directory" else ""
            else:
                suffix = f"_{index:03d}" if index else ""
                filename = f"{first.path.stem}{suffix}{first.path.suffix}"
                filenames = [filename]
                relink_name = filename

            longest = max([relink_name, *filenames], key=len)
            directory = self.directory_within_limit(parts, longest)
            files = [directory / name for name in filenames]
            pattern = resource.filename_pattern(relink_name)
            names = {os.path.normcase(name) for name in filenames}
            if self.available(directory, names, pattern, resource.files, files):
                return directory / relink_name, files, pattern
            index += 1

    def directory_within_limit(self, parts, longest):
        for offset in range(len(parts) + 1):
            directory = self.root.joinpath(*parts[offset:])
            if len(str(directory / longest)) <= self.max_path_length:
                check_destination(self.project, directory)
                if directory.exists() and not directory.is_dir():
                    continue
                return directory
        raise ValueError(f"Cannot fit {longest} within {self.max_path_length} characters at {self.root}")

    def available(self, directory, names, pattern, media, files):
        for existing_pattern, existing_names in self.patterns[directory]:
            if any(existing_pattern.fullmatch(name) and name not in existing_names for name in names):
                return False

        if pattern and directory.is_dir():
            for entry in directory.iterdir():
                name = os.path.normcase(entry.name)
                if pattern.fullmatch(name) and name not in names:
                    return False

        return all(
            (not path.exists() and not path.is_symlink()) or same_contents(item, path)
            for item, path in zip(media, files)
        )

    def reserve(self, target, files, pattern):
        if pattern:
            names = {os.path.normcase(path.name) for path in files}
            self.patterns[target.parent].append((pattern, names))


def copy_media(media, destination, project):
    check_destination(project, destination)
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
