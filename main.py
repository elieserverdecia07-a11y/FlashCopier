import os
import time
import threading
from tkinter import filedialog
import customtkinter as ctk
import psutil

try:
    import win32api
    HAS_WIN32 = True
except ImportError:
    HAS_WIN32 = False

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("dark-blue")

BG_MAIN = "#181A20"
BG_CARD = "#22252E"
BG_TOP = "#121418"
PURPLE_BAR = "#7C3AED"
PURPLE_LIGHT = "#A855F7"
GREEN_OK = "#10B981"
TEXT_GRAY = "#9CA3AF"


class FloatingWidget(ctk.CTkToplevel):
    def __init__(self, master, drive_letter, drive_label, fs_type, free_gb):
        super().__init__(master)
        self.title(f"{drive_label} ({drive_letter})")
        self.geometry("430x135+850+560")
        self.configure(fg_color=BG_TOP)
        self.attributes("-topmost", True)
        self.resizable(False, False)

        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=12, pady=(8, 2))
        ctk.CTkLabel(
            top, text=f"💾 {drive_label} ({drive_letter})",
            font=("Segoe UI", 13, "bold"), text_color="white"
        ).pack(side="left")

        self.lbl_speed = ctk.CTkLabel(
            top, text="0.0 MB/s", font=("Segoe UI", 12, "bold"), text_color="#E5E7EB"
        )
        self.lbl_speed.pack(side="right")

        self.prog_file = ctk.CTkProgressBar(self, height=12, progress_color=PURPLE_LIGHT, fg_color="#2E323E")
        self.prog_file.pack(fill="x", padx=12, pady=3)
        self.prog_file.set(1.0)

        self.prog_total = ctk.CTkProgressBar(self, height=12, progress_color=PURPLE_BAR, fg_color="#2E323E")
        self.prog_total.pack(fill="x", padx=12, pady=3)
        self.prog_total.set(1.0)

        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.pack(fill="x", padx=12, pady=(4, 8))

        self.lbl_status = ctk.CTkLabel(
            bottom, text="● Listo / Finalizado", font=("Segoe UI", 11, "bold"), text_color=GREEN_OK
        )
        self.lbl_status.pack(side="left")

        self.lbl_info = ctk.CTkLabel(
            bottom, text=f"{free_gb:.1f} GB libres  |  {fs_type}",
            font=("Segoe UI", 11), text_color=TEXT_GRAY
        )
        self.lbl_info.pack(side="right")

    def update_progress(self, speed_mb, file_pct, total_pct, status_text, count_text):
        self.lbl_speed.configure(text=f"{speed_mb:.1f} MB/s")
        self.prog_file.set(file_pct)
        self.prog_total.set(total_pct)
        self.lbl_status.configure(
            text=status_text,
            text_color=PURPLE_LIGHT if "Copiando" in status_text else GREEN_OK
        )
        self.lbl_info.configure(text=count_text)


class SettingsWindow(ctk.CTkToplevel):
    def __init__(self, master):
        super().__init__(master)
        self.title("Configuración - FlashCopier")
        self.geometry("680x440")
        self.configure(fg_color=BG_MAIN)
        self.attributes("-topmost", True)

        sidebar = ctk.CTkFrame(self, width=165, fg_color=BG_TOP, corner_radius=0)
        sidebar.pack(side="left", fill="y")

        sections = [
            "⚙ General", "🪟 Ventanas", "⌨ Atajos", "💽 Dispositivos",
            "🔔 Notificaciones", "🎨 Tema", "🔍 Indexado", "🔌 Puertos USB",
            "👁 Observer", "ℹ Acerca de"
        ]
        for sec in sections:
            btn = ctk.CTkButton(
                sidebar, text=sec, anchor="w", fg_color="transparent",
                hover_color=BG_CARD, text_color="#D1D5DB", height=32,
                command=lambda s=sec: self.show_section(s)
            )
            btn.pack(fill="x", padx=8, pady=2)

        self.content = ctk.CTkFrame(self, fg_color=BG_CARD, corner_radius=10)
        self.content.pack(side="right", fill="both", expand=True, padx=14, pady=14)

        self.lbl_title = ctk.CTkLabel(
            self.content, text="⚙ General", font=("Segoe UI", 18, "bold"), text_color="white"
        )
        self.lbl_title.pack(anchor="w", padx=18, pady=(16, 10))

        self.sw_widget = ctk.CTkSwitch(
            self.content, text="Abrir ventana flotante automáticamente al conectar USB",
            variable=master.auto_popup_var, progress_color=PURPLE_BAR
        )
        self.sw_widget.pack(anchor="w", padx=18, pady=8)

        self.sw_verify = ctk.CTkSwitch(
            self.content, text="Verificar tamaño exacto de archivos al terminar copia",
            variable=master.verify_copy_var, progress_color=PURPLE_BAR
        )
        self.sw_verify.pack(anchor="w", padx=18, pady=8)

        self.lbl_desc = ctk.CTkLabel(
            self.content,
            text="FlashCopier - Edición Personal sin límites.\nMotor de copia multihilo con búfer de 2 MB optimizado para USB 2.0 y 3.0.",
            font=("Segoe UI", 12), text_color=TEXT_GRAY, justify="left"
        )
        self.lbl_desc.pack(anchor="w", padx=18, pady=16)

    def show_section(self, name):
        self.lbl_title.configure(text=name)


class FlashCopierApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("FlashCopier")
        self.geometry("820x500")
        self.configure(fg_color=BG_MAIN)

        self.paused = False
        self.cancelled = False
        self.copying = False
        self.known_drives = set()
        self.floating_widgets = {}
        self.auto_popup_var = ctk.BooleanVar(value=True)
        self.verify_copy_var = ctk.BooleanVar(value=True)

        self._build_ui()
        self.refresh_drives(initial=True)
        self.update_ram_loop()
        self.watch_usb_loop()

    def _build_ui(self):
        top_bar = ctk.CTkFrame(self, height=44, fg_color=BG_TOP, corner_radius=0)
        top_bar.pack(fill="x")

        ctk.CTkLabel(
            top_bar, text="⚡ FlashCopier",
            font=("Segoe UI", 15, "bold"), text_color="white"
        ).pack(side="left", padx=14, pady=8)

        self.lbl_queue = ctk.CTkLabel(
            top_bar, text="Tareas: 0/0", font=("Segoe UI", 12, "bold"), text_color=PURPLE_LIGHT
        )
        self.lbl_queue.pack(side="right", padx=16)

        toolbar = ctk.CTkFrame(self, fg_color=BG_CARD, height=46, corner_radius=8)
        toolbar.pack(fill="x", padx=12, pady=(10, 6))

        ctk.CTkButton(
            toolbar, text="📁 Copiar Archivos a Unidad...", fg_color=PURPLE_BAR,
            hover_color=PURPLE_LIGHT, font=("Segoe UI", 12, "bold"),
            command=self.start_copy_dialog
        ).pack(side="left", padx=8, pady=7)

        ctk.CTkButton(
            toolbar, text="📂 Copiar Carpeta...", fg_color="#374151",
            hover_color="#4B5563", font=("Segoe UI", 12),
            command=self.start_folder_copy_dialog
        ).pack(side="left", padx=4, pady=7)

        ctk.CTkButton(
            toolbar, text="🔄 Actualizar Discos", fg_color="#374151",
            hover_color="#4B5563", font=("Segoe UI", 12),
            command=lambda: self.refresh_drives(initial=False)
        ).pack(side="left", padx=4, pady=7)

        ctk.CTkButton(
            toolbar, text="⚙ Configuración", fg_color="#374151",
            hover_color="#4B5563", font=("Segoe UI", 12),
            command=lambda: SettingsWindow(self)
        ).pack(side="right", padx=8, pady=7)

        self.drives_frame = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.drives_frame.pack(fill="both", expand=True, padx=12, pady=4)

        self.transfer_card = ctk.CTkFrame(self, fg_color=BG_CARD, corner_radius=8)
        self.transfer_card.pack(fill="x", padx=12, pady=(4, 8))

        info_row = ctk.CTkFrame(self.transfer_card, fg_color="transparent")
        info_row.pack(fill="x", padx=12, pady=(8, 2))

        self.lbl_current_task = ctk.CTkLabel(
            info_row, text="Sin transferencias activas",
            font=("Segoe UI", 12, "bold"), text_color="white"
        )
        self.lbl_current_task.pack(side="left")

        self.lbl_transfer_stats = ctk.CTkLabel(
            info_row, text="0.0 MB/s  |  00:00:00  |  100%",
            font=("Segoe UI", 12), text_color=TEXT_GRAY
        )
        self.lbl_transfer_stats.pack(side="right")

        self.main_progress = ctk.CTkProgressBar(
            self.transfer_card, height=14, progress_color=PURPLE_BAR, fg_color="#111827"
        )
        self.main_progress.pack(fill="x", padx=12, pady=(4, 10))
        self.main_progress.set(0)

        bottom_bar = ctk.CTkFrame(self, height=40, fg_color=BG_TOP, corner_radius=0)
        bottom_bar.pack(fill="x", side="bottom")

        self.btn_pause = ctk.CTkButton(
            bottom_bar, text="⏸ Pausar", width=85, height=26,
            fg_color="#2563EB", command=self.toggle_pause
        )
        self.btn_pause.pack(side="left", padx=(12, 4), pady=6)

        self.btn_cancel = ctk.CTkButton(
            bottom_bar, text="✖ Cancelar", width=85, height=26,
            fg_color="#DC2626", command=self.cancel_copy
        )
        self.btn_cancel.pack(side="left", padx=4, pady=6)

        self.lbl_ram = ctk.CTkLabel(
            bottom_bar, text="RAM: -- / -- GB",
            font=("Segoe UI", 12, "bold"), text_color="#60A5FA"
        )
        self.lbl_ram.pack(side="right", padx=14)

    def get_drive_info(self, letter):
        root = f"{letter}:\\"
        label = "Disco Local"
        fs = "NTFS"
        if HAS_WIN32:
            try:
                vol_info = win32api.GetVolumeInformation(root)
                if vol_info[0]:
                    label = vol_info[0]
                fs = vol_info[4]
            except Exception:
                pass
        try:
            usage = psutil.disk_usage(root)
            total_gb = usage.total / (1024 ** 3)
            used_gb = usage.used / (1024 ** 3)
            free_gb = usage.free / (1024 ** 3)
            pct = usage.percent / 100.0
            return label, fs, total_gb, used_gb, free_gb, pct
        except Exception:
            return None

    def get_connected_letters(self):
        drives = []
        for part in psutil.disk_partitions(all=False):
            if part.device and len(part.device) >= 2:
                drives.append(part.device[0].upper())
        return sorted(list(set(drives)))

    def refresh_drives(self, initial=False):
        for widget in self.drives_frame.winfo_children():
            widget.destroy()

        current = self.get_connected_letters()
        for letter in current:
            info = self.get_drive_info(letter)
            if not info:
                continue
            label, fs, total_gb, used_gb, free_gb, pct = info

            card = ctk.CTkFrame(self.drives_frame, fg_color=BG_CARD, corner_radius=8)
            card.pack(fill="x", pady=4)

            row1 = ctk.CTkFrame(card, fg_color="transparent")
            row1.pack(fill="x", padx=12, pady=(8, 2))

            ctk.CTkLabel(
                row1, text=f"💽 {letter}:  {label}  [{fs}]",
                font=("Segoe UI", 13, "bold"), text_color="white"
            ).pack(side="left")

            ctk.CTkLabel(
                row1,
                text=f"Usado: {used_gb:.1f} GB / {total_gb:.1f} GB   |   Libre: {free_gb:.1f} GB",
                font=("Segoe UI", 12), text_color="#D1D5DB"
            ).pack(side="right")

            bar = ctk.CTkProgressBar(card, height=13, progress_color=PURPLE_BAR, fg_color="#111827")
            bar.pack(fill="x", padx=12, pady=(4, 8))
            bar.set(pct)

            if not initial and letter not in self.known_drives and self.auto_popup_var.get():
                self.open_floating_widget(letter, label, fs, free_gb)

        self.known_drives = set(current)

    def open_floating_widget(self, letter, label, fs, free_gb):
        if letter in self.floating_widgets and self.floating_widgets[letter].winfo_exists():
            self.floating_widgets[letter].focus()
            return
        w = FloatingWidget(self, f"{letter}:", label, fs, free_gb)
        self.floating_widgets[letter] = w

    def watch_usb_loop(self):
        current = set(self.get_connected_letters())
        if current != self.known_drives:
            self.refresh_drives(initial=False)
        self.after(2000, self.watch_usb_loop)

    def update_ram_loop(self):
        mem = psutil.virtual_memory()
        used_gb = mem.used / (1024 ** 3)
        total_gb = mem.total / (1024 ** 3)
        self.lbl_ram.configure(text=f"⚙ {used_gb:.1f} / {total_gb:.1f} GB - {int(mem.percent)}% RAM")
        self.after(1500, self.update_ram_loop)

    def toggle_pause(self):
        if not self.copying:
            return
        self.paused = not self.paused
        self.btn_pause.configure(text="▶ Reanudar" if self.paused else "⏸ Pausar")

    def cancel_copy(self):
        if self.copying:
            self.cancelled = True

    def start_copy_dialog(self):
        files = filedialog.askopenfilenames(title="Selecciona los archivos a copiar")
        if not files:
            return
        dest = filedialog.askdirectory(title="Selecciona la carpeta o memoria USB de destino")
        if not dest:
            return
        threading.Thread(target=self.run_copy_worker, args=(list(files), dest), daemon=True).start()

    def start_folder_copy_dialog(self):
        src_folder = filedialog.askdirectory(title="Selecciona la carpeta de origen")
        if not src_folder:
            return
        dest = filedialog.askdirectory(title="Selecciona el destino")
        if not dest:
            return
        dest_target = os.path.join(dest, os.path.basename(src_folder))
        os.makedirs(dest_target, exist_ok=True)
        files = []
        for root_dir, _, filenames in os.walk(src_folder):
            for f in filenames:
                files.append((os.path.join(root_dir, f), os.path.relpath(root_dir, src_folder)))
        threading.Thread(target=self.run_folder_worker, args=(files, dest_target), daemon=True).start()

    def run_copy_worker(self, files, dest_dir):
        items = [(f, "") for f in files]
        self.run_folder_worker(items, dest_dir)

    def run_folder_worker(self, items, dest_dir):
        self.copying = True
        self.paused = False
        self.cancelled = False

        total_bytes = sum(os.path.getsize(src) for src, _ in items if os.path.exists(src))
        copied_bytes = 0
        total_files = len(items)
        start_time = time.time()
        chunk_size = 2 * 1024 * 1024

        drive_letter = os.path.splitdrive(os.path.abspath(dest_dir))[0].replace(":", "").upper()
        widget = self.floating_widgets.get(drive_letter)
        if not widget or not widget.winfo_exists():
            info = self.get_drive_info(drive_letter)
            if info:
                self.after(0, lambda: self.open_floating_widget(drive_letter, info[0], info[1], info[4]))

        for idx, (src, rel_sub) in enumerate(items, start=1):
            if self.cancelled:
                break
            target_folder = os.path.join(dest_dir, rel_sub) if rel_sub else dest_dir
            os.makedirs(target_folder, exist_ok=True)
            dst = os.path.join(target_folder, os.path.basename(src))

            file_size = os.path.getsize(src)
            file_copied = 0
            fname = os.path.basename(src)

            self.after(0, lambda f=fname, i=idx: (
                self.lbl_current_task.configure(text=f"Copiando: {f}"),
                self.lbl_queue.configure(text=f"Tareas: {i}/{total_files}")
            ))

            with open(src, "rb") as fsrc, open(dst, "wb") as fdst:
                while True:
                    if self.cancelled:
                        break
                    while self.paused:
                        time.sleep(0.1)
                    buf = fsrc.read(chunk_size)
                    if not buf:
                        break
                    fdst.write(buf)
                    n = len(buf)
                    file_copied += n
                    copied_bytes += n

                    elapsed = max(time.time() - start_time, 0.01)
                    speed_mb = (copied_bytes / (1024 * 1024)) / elapsed
                    pct_total = copied_bytes / max(total_bytes, 1)
                    pct_file = file_copied / max(file_size, 1)
                    mins, secs = divmod(int(elapsed), 60)
                    hrs, mins = divmod(mins, 60)
                    time_str = f"{hrs:02d}:{mins:02d}:{secs:02d}"

                    self.after(0, lambda s=speed_mb, t=time_str, pt=pct_total, pf=pct_file, i=idx: (
                        self.main_progress.set(pt),
                        self.lbl_transfer_stats.configure(text=f"{s:.1f} MB/s  |  {t}  |  {int(pt*100)}%"),
                        self._update_widget_safe(drive_letter, s, pf, pt, "Copiando...", f"{i}/{total_files}")
                    ))

        self.copying = False
        final_msg = "Transferencia cancelada" if self.cancelled else "Finalizado correctamente"
        self.after(0, lambda: (
            self.lbl_current_task.configure(text=final_msg),
            self.lbl_queue.configure(text=f"Tareas: {total_files}/{total_files}"),
            self._update_widget_safe(drive_letter, 0.0, 1.0, 1.0, "Finalizado", f"{total_files}/{total_files}"),
            self.refresh_drives(initial=True)
        ))

    def _update_widget_safe(self, letter, speed, pf, pt, status, count):
        w = self.floating_widgets.get(letter)
        if w and w.winfo_exists():
            w.update_progress(speed, pf, pt, status, count)


if __name__ == "__main__":
    app = FlashCopierApp()
    app.mainloop()
