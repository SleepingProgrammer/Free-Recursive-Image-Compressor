import os
import sys
import subprocess
import shutil

from PIL import Image

VALID_EXTENSIONS = {'.png', '.jpg', '.jpeg', '.webp', '.gif'}


def _find_oxipng():
    # Prefer oxipng bundled next to the exe so the tool is fully portable
    if getattr(sys, 'frozen', False):
        app_dir = os.path.dirname(sys.executable)
    else:
        app_dir = os.path.dirname(os.path.abspath(__file__))
    local = os.path.join(app_dir, "oxipng.exe" if sys.platform == "win32" else "oxipng")
    if os.path.isfile(local):
        return local
    return shutil.which("oxipng")


OXIPNG_PATH = _find_oxipng()
OXIPNG_AVAILABLE = OXIPNG_PATH is not None


def compress_png(filepath, temp_filepath):
    if OXIPNG_AVAILABLE:
        # oxipng gives significantly better lossless compression than Pillow alone
        result = subprocess.run(
            [OXIPNG_PATH, "-o", "4", "--strip", "safe", "-", "--out", temp_filepath],
            stdin=open(filepath, "rb"),
            capture_output=True
        )
        if result.returncode == 0 and os.path.exists(temp_filepath):
            return
    # Fall back to Pillow
    with Image.open(filepath) as img:
        img.save(temp_filepath, "PNG", optimize=True, compress_level=9)


def compress_image(filepath):
    ext = os.path.splitext(filepath)[1].lower()
    if ext not in VALID_EXTENSIONS:
        return False

    try:
        original_size = os.path.getsize(filepath)
        temp_filepath = filepath + ".tmp"

        with Image.open(filepath) as img:
            if ext == '.png':
                compress_png(filepath, temp_filepath)
            elif ext in {'.jpg', '.jpeg'}:
                try:
                    img.save(temp_filepath, "JPEG", optimize=True, quality="keep")
                except (ValueError, TypeError):
                    img.save(temp_filepath, "JPEG", optimize=True, quality=100)
            elif ext == '.webp':
                img.save(temp_filepath, "WEBP", lossless=True, method=6)
            elif ext == '.gif':
                img.save(temp_filepath, "GIF", optimize=True)

        new_size = os.path.getsize(temp_filepath)

        if new_size < original_size:
            os.replace(temp_filepath, filepath)
            saved = original_size - new_size
            print(f"  Compressed {os.path.basename(filepath)}: saved {saved / 1024:.2f} KB ({saved / original_size * 100:.1f}%)")
            return True
        else:
            os.remove(temp_filepath)
            print(f"  Skipped    {os.path.basename(filepath)}: already optimal")
            return False

    except Exception as e:
        if os.path.exists(filepath + ".tmp"):
            os.remove(filepath + ".tmp")
        print(f"  Error      {os.path.basename(filepath)}: {e}")
        return False


def pick_directory():
    if getattr(sys, 'frozen', False):
        exe_dir = os.path.dirname(sys.executable)
    else:
        exe_dir = os.path.dirname(os.path.abspath(__file__))

    print("Image Compressor")
    print()
    print("  1  Compress images in this folder")
    print("  2  Choose a folder (drag it onto this window, then press Enter)")
    print()

    while True:
        choice = input("Select option: ").strip()
        if choice == "1":
            return exe_dir
        elif choice == "2":
            print()
            path = input("Drag a folder here and press Enter: ").strip().strip('"')
            if os.path.isdir(path):
                return path
            print(f"  Not a valid folder: {path}")
        else:
            print("  Please press 1 or 2.")


def main():
    if len(sys.argv) > 1:
        target_dir = sys.argv[1]
    else:
        target_dir = pick_directory()
        print()

    if not os.path.isdir(target_dir):
        print(f"Error: Directory '{target_dir}' does not exist.")
        sys.exit(1)

    print(f"Scanning: {target_dir}")
    if OXIPNG_AVAILABLE:
        print("oxipng detected — using it for enhanced PNG compression")
    print()

    total_original = 0
    total_saved = 0
    processed = 0
    compressed = 0

    for root, _, files in os.walk(target_dir):
        for file in files:
            ext = os.path.splitext(file)[1].lower()
            if ext not in VALID_EXTENSIONS:
                continue

            filepath = os.path.join(root, file)
            original_size = os.path.getsize(filepath)
            processed += 1
            total_original += original_size

            if compress_image(filepath):
                compressed += 1
                total_saved += original_size - os.path.getsize(filepath)

    print()
    print("--- Summary ---")
    print(f"Processed:  {processed} image(s)")
    print(f"Compressed: {compressed} image(s)")
    print(f"Original:   {total_original / (1024 * 1024):.2f} MB")
    print(f"Saved:      {total_saved / (1024 * 1024):.2f} MB", end="")
    if total_original > 0:
        print(f"  ({total_saved / total_original * 100:.1f}%)")
    else:
        print()


if __name__ == "__main__":
    main()
    input("\nPress Enter to exit...")
