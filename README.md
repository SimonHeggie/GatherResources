# Gather Resources

**GET YOUR SHIT TOGETHER.**

Gather Resources is Blender’s answer to After Effects’ Collect Files. It collects the media used by a `.blend` and updates the links so you can take the project somewhere else. It handles textures, image sequences, UDIMs, video and audio strips, and mesh sequence caches.

<img src="GatherResources.png" width="420" alt="Gather Resources in Blender’s External Data menu">

## Install

Works with Blender 4.2 LTS and newer. Get it from [Blender Extensions](https://extensions.blender.org/add-ons/gather-resources/) or download a ZIP from [GitHub Releases](https://github.com/SimonHeggie/GatherResources/releases) and choose **Install from Disk** in Blender.

## Gather a project

Save your `.blend`, then choose **File → External Data → Gather Resources**. The first run asks where to put the files. By default it copies them into `textures/` beside the project. Save the `.blend` again when you want to keep the new paths.

The add-on remembers what you choose. Hold **Shift** when you click **Gather Resources** to open setup again, or change the defaults in **Preferences → Add-ons → Gather Resources**. For Copy, **F9** opens Blender’s last-operation settings. Files copied by an earlier pass can still be on disk after you adjust those settings.

## Folders

Call the collection folder whatever suits the project. Turn **Use Collection Folder** off to gather beside the `.blend` itself. For a flat collection, switch off **Retain Source Hierarchy** and leave **Lookup Folder** blank.

If you set **Lookup Folder** to `Footage`, then `job/Footage/Shot_03/plate.png` gathers as `Shot_03/plate.png` inside the destination. This works with hierarchy retention off. **Collapse Single-Child Folders** shortens paths like `duck/bee/rocket/rabbit.png` to `rocket/rabbit.png`. **Maximum Path Length** defaults to 240 characters and drops outer source folders when the full path gets too long.

## Copy or move?

Copy is the default. **Move** saves the relinked project before it removes the originals, so use it when the media belongs to this project. If a file is missing or the gather fails, the originals stay put.

**Remove Empty Source Folders** is off by default. If you turn it on, **Remove Empty Parents** also walks up the source tree until it hits a folder that still has something in it. Leave cleanup off if those folders are part of a project template.

## Found a bug?

[Open an issue](https://github.com/SimonHeggie/GatherResources/issues) with your Blender version, your Gather Resources version, and the steps to reproduce it. A small `.blend` and the terminal output are especially helpful for path bugs.

## Build from source

Run these from the repository root.

```sh
blender --command extension build
blender -b --factory-startup --python-exit-code 1 --python tests/blender_gather.py
```

[GPL-3.0-or-later](LICENSE) · © 2024–2026 Simon Heggie
