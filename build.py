"""
Build script to create a standalone macOS .app bundle + .dmg using PyInstaller.
Bundles Playwright browsers and all dependencies.
"""

import os
import sys
import subprocess
import shutil
import glob


def find_playwright_browsers():
    """Find the Playwright browser installation directory."""
    if sys.platform == "win32":
        base = os.path.join(os.environ.get("LOCALAPPDATA", ""), "ms-playwright")
    elif sys.platform == "darwin":
        base = os.path.join(os.path.expanduser("~"), "Library", "Caches", "ms-playwright")
    else:
        base = os.path.join(os.path.expanduser("~"), ".cache", "ms-playwright")

    if os.path.exists(base):
        return base
    return None


def create_dmg(base_dir, app_path):
    """Create a .dmg file from the .app bundle."""
    dmg_path = os.path.join(base_dir, "dist", "MercariInventory.dmg")

    # Remove old dmg if exists
    if os.path.exists(dmg_path):
        os.remove(dmg_path)

    # Create a temporary folder for DMG contents
    dmg_src = os.path.join(base_dir, "dist", "dmg_contents")
    if os.path.exists(dmg_src):
        shutil.rmtree(dmg_src)
    os.makedirs(dmg_src)

    # Copy .app into it
    shutil.copytree(app_path, os.path.join(dmg_src, "MercariInventory.app"))

    # Copy credentials.json next to app so user has a template
    cred_src = os.path.join(base_dir, "credentials.json")
    if os.path.exists(cred_src):
        shutil.copy2(cred_src, os.path.join(dmg_src, "credentials.json"))

    print("\nCreating DMG...")
    cmd = [
        "hdiutil", "create",
        "-volname", "MercariInventory",
        "-srcfolder", dmg_src,
        "-ov",
        "-format", "UDZO",
        dmg_path,
    ]
    result = subprocess.run(cmd)

    # Cleanup temp folder
    shutil.rmtree(dmg_src, ignore_errors=True)

    if result.returncode == 0:
        print(f"DMG created: {dmg_path}")
        return dmg_path
    else:
        print("DMG creation failed!")
        return None


def build():
    base_dir = os.path.dirname(os.path.abspath(__file__))

    # Find Playwright browsers
    pw_browsers = find_playwright_browsers()
    if not pw_browsers:
        print("ERROR: Playwright browsers not found. Run: playwright install chromium")
        sys.exit(1)

    # Find chromium headless shell only (not full Chromium.app which breaks codesign)
    headless_dirs = glob.glob(os.path.join(pw_browsers, "chromium_headless_shell-*"))
    if not headless_dirs:
        print("ERROR: Chromium headless shell not found. Run: playwright install chromium")
        sys.exit(1)

    # Use only the latest version
    headless_dir = sorted(headless_dirs)[-1]
    print(f"Found Playwright browsers at: {pw_browsers}")
    print(f"Using headless shell: {headless_dir}")

    # Build add-data arguments — only headless shell (not full Chromium.app)
    sep = ":"
    add_data_args = []

    dir_name = os.path.basename(headless_dir)
    add_data_args.extend(["--add-data", f"{headless_dir}{sep}ms-playwright/{dir_name}"])

    # Also include ffmpeg if present
    ffmpeg_dirs = glob.glob(os.path.join(pw_browsers, "ffmpeg*"))
    for d in ffmpeg_dirs:
        dir_name = os.path.basename(d)
        add_data_args.extend(["--add-data", f"{d}{sep}ms-playwright/{dir_name}"])

    # Templates directory
    templates_dir = os.path.join(base_dir, "templates")
    add_data_args.extend(["--add-data", f"{templates_dir}{sep}templates"])

    # Build command - create a single-file executable
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--name", "MercariInventory",
        "--onefile",
        "--console",
        "--noconfirm",
        "--clean",
        # Hidden imports
        "--hidden-import", "playwright",
        "--hidden-import", "playwright.sync_api",
        "--hidden-import", "gspread",
        "--hidden-import", "google.auth",
        "--hidden-import", "google.oauth2",
        "--hidden-import", "google.oauth2.service_account",
        # Data files
        *add_data_args,
        # Entry point
        os.path.join(base_dir, "app.py"),
    ]

    print(f"\nRunning PyInstaller...")
    print(f"Command: {' '.join(cmd)}\n")

    result = subprocess.run(cmd, cwd=base_dir)

    if result.returncode != 0:
        print("\nBUILD FAILED!")
        sys.exit(1)

    exe_path = os.path.join(base_dir, "dist", "MercariInventory")

    if not os.path.exists(exe_path):
        print(f"\nWARNING: Executable not found at {exe_path}")
        print("Check dist/ folder for output.")
        sys.exit(1)

    print(f"\n{'='*60}")
    print(f"BUILD SUCCESSFUL!")
    print(f"Executable: {exe_path}")
    print(f"{'='*60}")

    print(f"\nTo use:")
    print(f"  1. Place credentials.json next to the executable")
    print(f"  2. Run: ./dist/MercariInventory")
    print(f"{'='*60}")
    sys.exit(0)


if __name__ == "__main__":
    build()
