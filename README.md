# Gather Resources — the Blender way to collect your project’s media

Collect / assemble / gather all external resources into a single folder with one click.  
Or, in plain English: **GET YOUR SHIT TOGETHER.**

<img src="GatherResources.png" width="420">

Early testing shows it handles most production scenarios correctly —  
but as always: **Make back-ups if testing with major productions.**

---

## What This Add-on Does

**Gather Resources** scans your Blender project for:

- VSE video strips  
- Audio strips  
- Image textures, shader image sequences, and UDIM tiles  
- VSE stills and image sequences  
- Cache files (e.g., mesh sequence caches)  
- Other external media referenced by your `.blend`

It gathers the media into a folder beside your `.blend` and updates Blender's references. The default folder is `textures/`.

It’s basically **After Effects Collect Files**, but for Blender.

---

## How to Use

Once installed and enabled:

**File → External Data → Gather Resources**

Save your `.blend` first. **Gather Resources** opens setup the first time you use it. Confirming setup stores all the options in the add-on preferences. Later runs use those defaults immediately for Copy or Move. Copy shows its layout in Blender’s **Adjust Last Operation** panel at the bottom left of supported editors. Press **F9** to reopen that panel. Adjusting the operation updates the relinked paths and may leave files copied by the previous settings on disk.

The same layout controls are available under **Edit → Preferences → Add-ons → Gather Resources**. These settings supply defaults for new runs. Hold **Shift** while choosing **Gather Resources** to reopen setup and edit the saved settings, or enable **Show Setup on Next Gather** in preferences.

- **Use Collection Folder** puts the media under a folder such as `textures/` or `(Footage)/`. Turning it off places the resulting paths directly beside the saved project.
- **Retain Source Hierarchy** keeps project-relative folders. For media outside the project, Gather Resources builds the hierarchy below a recognized asset folder such as `media`, or keeps up to three nearby folders. Turn this setting off and clear **Lookup Folder** for a completely flat collection.
- **Lookup Folder** starts the hierarchy below the nearest source folder with that name, even when **Retain Source Hierarchy** is off. The match is case-insensitive. Unmatched files use the general hierarchy setting. Unmatched media already in the destination keeps its placement when a lookup folder is set.
- **Collapse Single-Child Folders** keeps the branching folders and the final source folder for the files being gathered. A lone `duck/bee/rocket/rabbit.png` becomes `rocket/rabbit.png`.
- **Maximum Path Length** defaults to 240 characters and counts the full destination path. Gather Resources drops outer source folders when needed. It reports a skipped resource if the collection folder and filename already exceed the limit.

Choose **Copy** or **Move** in the Gather Resources dialog. Move saves the relinked `.blend` before removing originals so reopening the project uses the new locations. Use it for media exclusive to this project. Missing media or collection failures leave the originals in place. **Remove Empty Source Folders** is off by default. When enabled, it removes folders that held successfully moved files and are now empty. **Remove Empty Parents** is enabled within that option by default and continues up the emptied source chain, including above the lookup folder. Cleanup stops at a folder that still contains something, the project or collection folder, or your home folder. For Copy, save the `.blend` when you are happy with the updated paths.

Grouped media gets a shared filename prefix when needed to resolve collisions in the same folder. Gather Resources exports packed stills and tiles, plus any embedded first frame in older sequence datablocks. The remaining sequence frames must be available on disk.

A summary appears in Blender's status bar. Missing paths and individual failures are logged to the terminal.

### Building from source

Run `blender --command extension build` from the repository root and use the resulting ZIP with **Install from Disk** in Blender.

Run the integration tests with `blender -b --factory-startup --python-exit-code 1 --python tests/blender_gather.py`.

---

## Roadmap

### Production / Stable (Current Phase)
- Full bug elimination  
- Hardened reliability for archiving, backup, and project transfer  

### Future Ideas
- **Cleanup Mode**  
  - Identify unused files  
  - Warn if other `.blend` files share dependencies  
  - Remove unreferenced assets for archiving  
- **Auto-Gather Mode** (toggle to run after saving or before rendering)

---

## Reporting Bugs

This add-on is new and will absolutely have bugs.  
Any testing you can provide is appreciated.

Submit issues here:  
https://github.com/SimonHeggie/GatherResources/issues

Please use the template below:

---

### 🐛 Bug Report Template

#### 1. Summary of the Issue
What went wrong?  
What did you expect to happen?

#### 2. Steps to Reproduce
1. Open Blender (include version).  
2. Set up scene with videos/images/audio/cache/etc.  
3. Run Gather Resources.  
4. Check the `textures/` directory.

#### 3. Expected vs. Actual Behaviour
Expected:  
Actual:

#### 4. System Information
- OS:  
- CPU:  
- GPU:  
- RAM:  
- Blender Version:
- Gather Resources version:

#### 5. Files and Formats Involved
Which types were present and which failed?

- Video (.mp4, .mkv, etc.)  
- Image (.png, .jpg, etc.)  
- Audio (.wav, .mp3, etc.)  
- Alembic (.abc)  
- Models (.fbx, .obj, etc.)

#### 6. Errors or Console Output
Paste any error messages or logs.

#### 7. Attempts to Fix / Workarounds (If Any)
What have you already tried?

#### 8. Additional Context
Does it happen always, or intermittently?  
Project-specific or global?

---

## License
GPL-3.0-or-later  
© 2024–2026 Simon Heggie
