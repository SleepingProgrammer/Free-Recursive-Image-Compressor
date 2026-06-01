import os
import sys
import subprocess
import shutil
import threading
import tkinter as tk
from tkinter import filedialog, messagebox
import time
import datetime

import customtkinter as ctk
from tkinterdnd2 import TkinterDnD, DND_FILES
from PIL import Image

IMAGE_EXTS = {'.png', '.jpg', '.jpeg', '.webp', '.gif'}
AUDIO_EXTS = {'.wav', '.mp3'}
VIDEO_EXTS = {'.mp4', '.mov'}
VALID_EXTENSIONS = IMAGE_EXTS | AUDIO_EXTS | VIDEO_EXTS
CRUNCH_THRESHOLD = 15  # % savings to earn [CRUNCH] vs [NIBBLE]


# ── oxipng discovery ──────────────────────────────────────────────────────────

def _find_oxipng():
    if getattr(sys, 'frozen', False):
        app_dir = os.path.dirname(sys.executable)
    else:
        app_dir = os.path.dirname(os.path.abspath(__file__))

    dep_path = os.path.join(app_dir, "Dependencies", "oxipng.exe" if sys.platform == "win32" else "oxipng")
    if os.path.isfile(dep_path):
        return dep_path

    local = os.path.join(app_dir, "oxipng.exe" if sys.platform == "win32" else "oxipng")
    if os.path.isfile(local):
        return local
    return shutil.which("oxipng")


OXIPNG_PATH = _find_oxipng()
OXIPNG_AVAILABLE = OXIPNG_PATH is not None


def _find_pngquant():
    if getattr(sys, 'frozen', False):
        app_dir = os.path.dirname(sys.executable)
    else:
        app_dir = os.path.dirname(os.path.abspath(__file__))

    dep_path = os.path.join(app_dir, "Dependencies", "pngquant.exe" if sys.platform == "win32" else "pngquant")
    if os.path.isfile(dep_path):
        return dep_path

    local = os.path.join(app_dir, "pngquant.exe" if sys.platform == "win32" else "pngquant")
    if os.path.isfile(local):
        return local
    return shutil.which("pngquant")


PNGQUANT_PATH = _find_pngquant()
PNGQUANT_AVAILABLE = PNGQUANT_PATH is not None


# ── ffmpeg discovery ──────────────────────────────────────────────────────────

def _find_ffmpeg():
    if getattr(sys, 'frozen', False):
        app_dir = os.path.dirname(sys.executable)
    else:
        app_dir = os.path.dirname(os.path.abspath(__file__))
        
    dep_path = os.path.join(app_dir, "Dependencies", "ffmpeg.exe" if sys.platform == "win32" else "ffmpeg")
    if os.path.isfile(dep_path):
        return dep_path
        
    local = os.path.join(app_dir, "ffmpeg.exe" if sys.platform == "win32" else "ffmpeg")
    if os.path.isfile(local):
        return local
    return shutil.which("ffmpeg")


FFMPEG_PATH = _find_ffmpeg()
FFMPEG_AVAILABLE = FFMPEG_PATH is not None


# ── Core compression ──────────────────────────────────────────────────────────

def compress_png(filepath, temp_filepath, lossy=False):
    source = filepath

    if lossy and PNGQUANT_AVAILABLE:
        quant_out = f"{filepath}.quant.png"
        result = subprocess.run(
            [PNGQUANT_PATH, "--quality=65-85", "--speed", "1", "--force",
             "--output", quant_out, source],
            capture_output=True,
        )
        if result.returncode == 0 and os.path.exists(quant_out):
            source = quant_out

    if OXIPNG_AVAILABLE:
        with open(source, "rb") as f:
            result = subprocess.run(
                [OXIPNG_PATH, "-o", "4", "--strip", "safe", "-", "--out", temp_filepath],
                stdin=f,
                capture_output=True,
            )
        if source != filepath and os.path.exists(source):
            os.remove(source)
        if result.returncode == 0 and os.path.exists(temp_filepath):
            return
    elif source != filepath and os.path.exists(source):
        os.replace(source, temp_filepath)
        return

    with Image.open(filepath) as img:
        img.save(temp_filepath, "PNG", optimize=True, compress_level=9)


def compress_file(filepath, do_images, do_audio, do_video, lossy_png=False):
    """Returns ('compressed', saved_bytes) | ('skipped', 0) | ('error', 0)"""
    ext = os.path.splitext(filepath)[1].lower()
    
    if ext in IMAGE_EXTS and not do_images:
        return "skipped", 0
    if ext in AUDIO_EXTS and not do_audio:
        return "skipped", 0
    if ext in VIDEO_EXTS and not do_video:
        return "skipped", 0
    if ext not in VALID_EXTENSIONS:
        return "skipped", 0

    try:
        original_size = os.path.getsize(filepath)
        temp_filepath = f"{filepath}.tmp{ext}"

        if ext in IMAGE_EXTS:
            with Image.open(filepath) as img:
                if ext == ".png":
                    compress_png(filepath, temp_filepath, lossy=lossy_png)
                elif ext in {".jpg", ".jpeg"}:
                    try:
                        img.save(temp_filepath, "JPEG", optimize=True, quality="keep")
                    except (ValueError, TypeError):
                        img.save(temp_filepath, "JPEG", optimize=True, quality=100)
                elif ext == ".webp":
                    img.save(temp_filepath, "WEBP", lossless=True, method=6)
                elif ext == ".gif":
                    img.save(temp_filepath, "GIF", optimize=True)

        elif ext in AUDIO_EXTS:
            if not FFMPEG_AVAILABLE:
                return "error", 0
            if ext == ".wav":
                result = subprocess.run([FFMPEG_PATH, "-y", "-i", filepath, "-ar", "44100", "-ac", "2", temp_filepath], capture_output=True)
            elif ext == ".mp3":
                result = subprocess.run([FFMPEG_PATH, "-y", "-i", filepath, "-ab", "128k", temp_filepath], capture_output=True)
            if result.returncode != 0:
                if os.path.exists(temp_filepath):
                    os.remove(temp_filepath)
                return "error", 0

        elif ext in VIDEO_EXTS:
            if not FFMPEG_AVAILABLE:
                return "error", 0
            result = subprocess.run([FFMPEG_PATH, "-y", "-i", filepath, "-vcodec", "libx264", "-crf", "24", "-acodec", "copy", temp_filepath], capture_output=True)
            if result.returncode != 0:
                if os.path.exists(temp_filepath):
                    os.remove(temp_filepath)
                return "error", 0

        if not os.path.exists(temp_filepath):
            return "error", 0

        new_size = os.path.getsize(temp_filepath)

        if new_size < original_size:
            os.replace(temp_filepath, filepath)
            return "compressed", original_size - new_size
        else:
            os.remove(temp_filepath)
            return "skipped", 0

    except Exception:
        tmp = f"{filepath}.tmp{ext}"
        if os.path.exists(tmp):
            os.remove(tmp)
        return "error", 0


# ── GUI ───────────────────────────────────────────────────────────────────────

def _get_resource_path(relative_path):
    if getattr(sys, 'frozen', False):
        base_path = getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))
    else:
        base_path = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_path, relative_path)


class ByteSizedApp(TkinterDnD.Tk):
    BG      = "#1e1e2e"
    PANEL   = "#181825"
    SURFACE = "#313244"
    ACCENT  = "#cba6f7"
    RED     = "#f38ba8"
    GREEN   = "#a6e3a1"
    YELLOW  = "#f9e2af"
    BLUE    = "#89b4fa"
    MUTED   = "#6c7086"
    TEXT    = "#cdd6f4"

    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")

        self.title("ByteSized")
        self.geometry("680x560")
        self.configure(bg=self.BG)
        self.minsize(500, 460)

        # Set title bar icon
        try:
            icon_path = _get_resource_path("ByteSized Logo.png")
            if os.path.exists(icon_path):
                img = tk.PhotoImage(file=icon_path)
                self.iconphoto(True, img)
        except Exception as e:
            pass

        self._running = False
        self._build_ui()

    def _build_ui(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(5, weight=1)

        # Header
        header = tk.Frame(self, bg=self.BG)
        header.grid(row=0, column=0, sticky="ew", padx=30, pady=(20, 0))
        tk.Label(header, text="ByteSized", bg=self.BG, fg=self.ACCENT,
                 font=("Segoe UI", 26, "bold")).pack(side="left")
        tk.Label(header, text="  Media Compressor", bg=self.BG, fg=self.MUTED,
                 font=("Segoe UI", 14)).pack(side="left", pady=(8, 0))

        tk.Label(self, text="Drop a folder below — we'll eat the bloat.",
                 bg=self.BG, fg=self.MUTED, font=("Segoe UI", 11)).grid(
                     row=1, column=0, padx=30, pady=(4, 10), sticky="w")

        # Settings
        settings_frame = tk.Frame(self, bg=self.BG)
        settings_frame.grid(row=2, column=0, pady=(0, 10), sticky="w", padx=30)
        
        self.do_images_var = tk.BooleanVar(value=True)
        self.do_audio_var = tk.BooleanVar(value=True)
        self.do_video_var = tk.BooleanVar(value=True)
        self.lossy_png_var = tk.BooleanVar(value=False)

        ctk.CTkCheckBox(
            settings_frame, text="Images (Crunch)", variable=self.do_images_var,
            fg_color=self.ACCENT, hover_color=self.MUTED, text_color=self.TEXT,
            font=ctk.CTkFont(size=12)
        ).pack(side="left", padx=(0, 15))

        ctk.CTkCheckBox(
            settings_frame, text="Audio (Chew)", variable=self.do_audio_var,
            fg_color=self.ACCENT, hover_color=self.MUTED, text_color=self.TEXT,
            font=ctk.CTkFont(size=12)
        ).pack(side="left", padx=(0, 15))

        ctk.CTkCheckBox(
            settings_frame, text="Video (Swallow)", variable=self.do_video_var,
            fg_color=self.ACCENT, hover_color=self.MUTED, text_color=self.TEXT,
            font=ctk.CTkFont(size=12)
        ).pack(side="left", padx=(0, 15))

        ctk.CTkCheckBox(
            settings_frame, text="Lossy PNG (slight color loss)", variable=self.lossy_png_var,
            fg_color=self.YELLOW, hover_color=self.MUTED, text_color=self.YELLOW,
            font=ctk.CTkFont(size=12)
        ).pack(side="left")

        # Drop zone
        self.drop_canvas = tk.Canvas(self, bg=self.PANEL, highlightthickness=0,
                                     height=140, cursor="hand2")
        self.drop_canvas.grid(row=3, column=0, sticky="ew", padx=30)
        self.drop_canvas.bind("<Configure>", lambda e: self._draw_drop_zone("idle"))
        self.drop_canvas.bind("<Button-1>", lambda e: self._pick_folder())

        self.drop_canvas.drop_target_register(DND_FILES)
        self.drop_canvas.dnd_bind("<<Drop>>",      self._on_drop)
        self.drop_canvas.dnd_bind("<<DragEnter>>", self._on_drag_enter)
        self.drop_canvas.dnd_bind("<<DragLeave>>", self._on_drag_leave)

        # Buttons
        btn_frame = tk.Frame(self, bg=self.BG)
        btn_frame.grid(row=4, column=0, pady=12)

        self.pick_btn = ctk.CTkButton(
            btn_frame, text="Pick Folder", command=self._pick_folder,
            width=160, height=38, fg_color=self.SURFACE, hover_color="#45475a",
            text_color=self.TEXT, font=ctk.CTkFont(size=13),
        )
        self.pick_btn.pack(side="left", padx=8)

        self.bite_btn = ctk.CTkButton(
            btn_frame, text="Bite Everything", command=self._bite_everything,
            width=180, height=38, fg_color=self.RED, hover_color="#e06c84",
            text_color="#1e1e2e", font=ctk.CTkFont(size=13, weight="bold"),
        )
        self.bite_btn.pack(side="left", padx=8)

        # Log area
        log_frame = tk.Frame(self, bg=self.BG)
        log_frame.grid(row=5, column=0, sticky="nsew", padx=30, pady=(0, 5))
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(1, weight=1)

        tk.Label(log_frame, text="Bite Log", bg=self.BG, fg=self.MUTED,
                 font=("Segoe UI", 10, "bold")).grid(row=0, column=0, sticky="w")

        self.log_text = tk.Text(
            log_frame, bg=self.PANEL, fg=self.TEXT, font=("Consolas", 10),
            relief="flat", state="disabled", wrap="none",
            selectbackground=self.SURFACE,
        )
        self.log_text.grid(row=1, column=0, sticky="nsew")

        sb = tk.Scrollbar(log_frame, command=self.log_text.yview, bg=self.PANEL)
        sb.grid(row=1, column=1, sticky="ns")
        self.log_text.configure(yscrollcommand=sb.set)

        self.log_text.tag_config("crunch",  foreground=self.GREEN)
        self.log_text.tag_config("nibble",  foreground=self.YELLOW)
        self.log_text.tag_config("sniff",   foreground=self.MUTED)
        self.log_text.tag_config("error",   foreground=self.RED)
        self.log_text.tag_config("info",    foreground=self.BLUE)
        self.log_text.tag_config("summary", foreground=self.ACCENT)

        # Status bar
        self.status_var = tk.StringVar(value="Ready to feast.")
        tk.Label(self, textvariable=self.status_var, bg=self.PANEL, fg=self.MUTED,
                 font=("Segoe UI", 10), anchor="w", padx=12).grid(
                     row=6, column=0, sticky="ew", ipady=5)

    # ── Drop zone drawing ─────────────────────────────────────────────────────

    def _draw_drop_zone(self, state):
        c = self.drop_canvas
        c.delete("all")
        w = c.winfo_width() or 620
        h = c.winfo_height() or 140

        if state == "hover":
            c.configure(bg="#1e2e1e")
            border = self.GREEN
            title  = ("Drop it!", self.GREEN, 16)
            sub    = ("We're hungry.", self.GREEN, 11)
        elif state == "running":
            c.configure(bg=self.PANEL)
            border = self.BLUE
            title  = ("Munching...", self.BLUE, 16)
            sub    = ("Sit tight.", self.MUTED, 11)
        else:
            c.configure(bg=self.PANEL)
            border = self.MUTED
            title  = ("Drop a folder here", self.ACCENT, 16)
            sub    = ("or click to browse", self.MUTED, 11)

        c.create_rectangle(6, 6, w - 6, h - 6, outline=border, width=2, dash=(10, 6))
        c.create_text(w // 2, h // 2 - 12, text=title[0], fill=title[1],
                      font=("Segoe UI", title[2], "bold"))
        c.create_text(w // 2, h // 2 + 14, text=sub[0], fill=sub[1],
                      font=("Segoe UI", sub[2]))

    # ── DnD handlers ──────────────────────────────────────────────────────────

    def _on_drag_enter(self, event):
        if not self._running:
            self._draw_drop_zone("hover")

    def _on_drag_leave(self, event):
        if not self._running:
            self._draw_drop_zone("idle")

    def _on_drop(self, event):
        self._draw_drop_zone("idle")
        if self._running:
            return
        path = self._parse_drop_data(event.data)
        if path and os.path.isdir(path):
            self._start_compression(path)
        else:
            messagebox.showerror("Not a folder", "Please drop a folder, not a file.")

    @staticmethod
    def _parse_drop_data(data):
        data = data.strip()
        if data.startswith("{"):
            return data[1 : data.index("}")]
        return data.split()[0]

    # ── Compression triggers ──────────────────────────────────────────────────

    def _pick_folder(self):
        if self._running:
            return
        path = filedialog.askdirectory(title="Choose a folder to compress")
        if path:
            self._start_compression(path)

    def _bite_everything(self):
        if self._running:
            return
        if not messagebox.askyesno(
            "Bite Everything?",
            "We're about to scan a folder of your choice and eat every scrap of bloat.\n\n"
            "Pick a drive root (e.g. C:\\) for a full drive feast.\n\n"
            "Ready?",
            icon="warning",
        ):
            return
        path = filedialog.askdirectory(title="Choose root to feast on")
        if path:
            self._start_compression(path)

    # ── Compression runner ────────────────────────────────────────────────────

    def _start_compression(self, directory):
        self._running = True
        self._set_buttons_enabled(False)
        self._draw_drop_zone("running")
        self._clear_log()
        self._log(f"Scanning: {directory}\n", "info")
        if OXIPNG_AVAILABLE:
            self._log("oxipng detected — enhanced PNG compression active\n", "info")
        if PNGQUANT_AVAILABLE:
            self._log("pngquant detected — lossy PNG compression available\n", "info")
        elif self.lossy_png_var.get():
            self._log("pngquant missing — lossy PNG checkbox has no effect\n", "error")
        if FFMPEG_AVAILABLE:
            self._log("ffmpeg detected — audio/video compression active\n", "info")
        elif self.do_audio_var.get() or self.do_video_var.get():
            self._log("ffmpeg missing — audio/video compression will fail\n", "error")
        self._log("\n", None)
        self.status_var.set("Munching away…")

        start_time = time.time()
        threading.Thread(
            target=self._run_compression, args=(directory, start_time), daemon=True
        ).start()

    def _run_compression(self, directory, start_time):
        total_original = 0
        total_saved    = 0
        processed      = 0
        compressed     = 0

        do_images = self.do_images_var.get()
        do_audio = self.do_audio_var.get()
        do_video = self.do_video_var.get()
        lossy_png = self.lossy_png_var.get()

        for root, _, files in os.walk(directory):
            for file in files:
                ext = os.path.splitext(file)[1].lower()
                if ext not in VALID_EXTENSIONS:
                    continue

                filepath       = os.path.join(root, file)
                original_size  = os.path.getsize(filepath)

                status, saved = compress_file(filepath, do_images, do_audio, do_video, lossy_png)

                if status == "skipped" and saved == 0:
                    is_active = (ext in IMAGE_EXTS and do_images) or (ext in AUDIO_EXTS and do_audio) or (ext in VIDEO_EXTS and do_video)
                    if not is_active:
                        continue

                processed     += 1
                total_original += original_size

                if status == "compressed":
                    compressed  += 1
                    total_saved += saved
                    pct  = saved / original_size * 100
                    if ext in IMAGE_EXTS:
                        verb = "[CRUNCH]" if pct >= CRUNCH_THRESHOLD else "[NIBBLE]"
                        tag  = "crunch"  if pct >= CRUNCH_THRESHOLD else "nibble"
                    elif ext in AUDIO_EXTS:
                        verb = "[CHEW]  "
                        tag  = "crunch"
                    elif ext in VIDEO_EXTS:
                        verb = "[SWALLOW]"
                        tag  = "crunch"
                    self.after(0, self._log,
                               f"{verb}  {file}  -{pct:.1f}%  ({saved/1024:.1f} KB)\n", tag)

                elif status == "skipped":
                    self.after(0, self._log,
                               f"[SNIFF]   {file}  (already optimal)\n", "sniff")

                else:
                    self.after(0, self._log, f"[ERROR]   {file}\n", "error")

        self.after(0, self._finish, directory, start_time, processed, compressed, total_original, total_saved)

    def _finish(self, directory, start_time, processed, compressed, total_original, total_saved):
        self._running = False
        self._set_buttons_enabled(True)
        self._draw_drop_zone("idle")

        duration = time.time() - start_time
        
        sep = "─" * 48
        mb  = total_saved / (1024 * 1024)
        orig_mb = total_original / (1024 * 1024)
        pct = f"  ({total_saved / total_original * 100:.1f}%)" if total_original else ""

        self._log(f"\n{sep}\n", "summary")
        self._log( "  Belly Full!\n",                              "summary")
        self._log(f"  Processed:   {processed} file(s)\n",       "summary")
        self._log(f"  Compressed:  {compressed} file(s)\n",      "summary")
        self._log(f"  Total Saved: {mb:.2f} MB{pct}\n",           "summary")
        self._log(f"  Time Taken:  {duration:.1f} seconds\n",    "summary")
        self._log(f"{sep}\n",                                      "summary")

        self.status_var.set(f"Feast complete! Consumed {mb:.2f} MB in {duration:.1f}s.")

        # Save to history log
        try:
            history_path = os.path.join(
                os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else os.path.dirname(os.path.abspath(__file__)),
                "compression_history.log"
            )
            with open(history_path, "a", encoding="utf-8") as f:
                f.write(f"Date: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
                f.write(f"Directory: {directory}\n")
                f.write(f"Processed: {processed} file(s)\n")
                f.write(f"Compressed: {compressed} file(s)\n")
                f.write(f"Original Size: {orig_mb:.2f} MB\n")
                f.write(f"Total Saved: {mb:.2f} MB{pct}\n")
                f.write(f"Duration: {duration:.1f} seconds\n")
                f.write("─" * 48 + "\n\n")
        except Exception as e:
            self._log(f"\nFailed to write history log: {e}\n", "error")

    # ── Log helpers ───────────────────────────────────────────────────────────

    def _log(self, text, tag=None):
        self.log_text.configure(state="normal")
        if tag:
            self.log_text.insert("end", text, tag)
        else:
            self.log_text.insert("end", text)
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _clear_log(self):
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

    def _set_buttons_enabled(self, enabled):
        state = "normal" if enabled else "disabled"
        self.pick_btn.configure(state=state)
        self.bite_btn.configure(state=state)


# ── Entry point ───────────────────────────────────────────────────────────────

def main():
    app = ByteSizedApp()
    app.mainloop()


if __name__ == "__main__":
    main()
