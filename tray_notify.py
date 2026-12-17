import sys
import threading
import customtkinter as ctk

def reproducir_tono():
    if sys.platform == "win32":
        try:
            import winsound
            winsound.MessageBeep(winsound.MB_ICONASTERISK)
        except Exception:
            pass

def mostrar_aviso_dispositivo(parent, titulo, detalle):
    threading.Thread(target=reproducir_tono, daemon=True).start()
    toast = ctk.CTkToplevel(parent)
    toast.overrideredirect(True)
    toast.attributes("-topmost", True)
    toast.configure(fg_color="#1f1f2e")
    w, h = 290, 74
    sw = toast.winfo_screenwidth()
    sh = toast.winfo_screenheight()
    toast.geometry(f"{w}x{h}+{sw - w - 16}+{sh - h - 56}")

    frame = ctk.CTkFrame(toast, fg_color="#2b2b3d", corner_radius=8)
    frame.pack(fill="both", expand=True, padx=2, pady=2)
    ctk.CTkLabel(frame, text=titulo, font=ctk.CTkFont(size=13, weight="bold")).pack(anchor="w", padx=12, pady=(10, 0))
    ctk.CTkLabel(frame, text=detalle, font=ctk.CTkFont(size=12)).pack(anchor="w", padx=12, pady=(0, 8))
    toast.after(4000, toast.destroy)
