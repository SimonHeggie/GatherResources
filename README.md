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

Save your `.blend` first. In the Gather Resources dialog, choose a destination folder relative to the `.blend` and a transfer mode.

- **Copy** keeps the original files. Save the `.blend` to keep the updated paths.
- **Move** saves the relinked `.blend` before removing the original files. Use it for media exclusive to this project. If a file is missing or a resource fails to collect, Gather Resources keeps the originals.

Shader sequences and UDIMs keep their filename patterns. A sequence or tile set that conflicts with existing media goes into its own folder. Gather Resources exports packed stills and tiles, plus any embedded first frame in older sequence datablocks. The remaining sequence frames must be available on disk.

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
