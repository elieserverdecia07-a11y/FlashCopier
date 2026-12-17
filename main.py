import json
import os
import threading
import time
from datetime import datetime, timedelta
import customtkinter as ctk
from tkinter import filedialog, messagebox
import psutil
from tray_notify import mostrar_aviso_dispositivo
from ui_devices import DeviceListPanel
from tray_icon import SystemTrayManager

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


class FlashCopierApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.overrideredirect(True)
        self.base_dir = os.path.dirname(os.path.abspath(__file__))
        self.historial_path = os.path.join(self.base_dir, "historial_copias.json")
        self.config_path = os.path.join(self.base_dir, "config_flashcopier.json")
        self.cfg = self._cargar_config()

        self.compacta = bool(self.cfg.get("ventana_compacta", False))
        self.acoplar_lado = self.cfg.get("acoplar_lado", "ninguno")
        self.origen_var = ctk.StringVar(value="")
        self.destino_var = ctk.StringVar(value=self.cfg.get("carpeta_favorita", ""))
        self.etiqueta_var = ctk.StringVar(value="Personal")
        self.hasta_donde_quepan_var = ctk.BooleanVar(value=bool(self.cfg.get("hasta_donde_quepan", False)))
        self.agregar_fecha_var = ctk.BooleanVar(value=bool(self.cfg.get("agregar_fecha", False)))
        self.al_finalizar_var = ctk.StringVar(value=self.cfg.get("al_finalizar", "No hacer nada"))
        self.formato_tiempo_var = ctk.StringVar(value=self.cfg.get("formato_tiempo", "Restante"))
        self.estado_var = ctk.StringVar(value="Listo para copiar")
        self.velocidad_var = ctk.StringVar(value="0.0 MB/s | 00:00:00")
        self.ram_var = ctk.StringVar(value="RAM: --")

        self._pausa_event = threading.Event()
        self._pausa_event.set()
        self._cancelar_flag = False
        self._copiando = False
        self._fallidos = []
        self._primera_carga_unidades = True

        self._construir_ui()
        self._aplicar_geometria()
        self._actualizar_ram()
        self._ciclo_unidades()

        self.tray = SystemTrayManager(
            on_show=lambda: self.after(0, self._mostrar_ventana),
            on_quit=lambda: self.after(0, self._salir_total),
            title="FlashCopier",
        )
        self.tray.start()

    def _cargar_config(self):
        base = {
            "carpeta_favorita": "", "hasta_donde_quepan": False, "agregar_fecha": False,
            "al_finalizar": "No hacer nada", "formato_tiempo": "Restante",
            "unidades_ocultas": [], "ventana_compacta": False, "acoplar_lado": "ninguno",
        }
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    d = json.load(f)
                    if isinstance(d, dict):
                        base.update(d)
            except Exception:
                pass
        return base

    def _guardar_config(self):
        self.cfg.update({
            "carpeta_favorita": self.destino_var.get().strip(),
            "hasta_donde_quepan": bool(self.hasta_donde_quepan_var.get()),
            "agregar_fecha": bool(self.agregar_fecha_var.get()),
            "al_finalizar": self.al_finalizar_var.get(),
            "formato_tiempo": self.formato_tiempo_var.get(),
            "ventana_compacta": bool(self.compacta),
            "acoplar_lado": self.acoplar_lado,
        })
        try:
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(self.cfg, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _construir_ui(self):
        self.top_bar = ctk.CTkFrame(self, height=38, fg_color="#14141f", corner_radius=0)
        self.top_bar.pack(fill="x")
        self.top_bar.bind("<ButtonPress-1>", self._iniciar_arrastre)
        self.top_bar.bind("<B1-Motion>", self._mover_ventana)
        self.top_bar.bind("<Enter>", lambda _e: self._mostrar_controles_top(True))
        self.top_bar.bind("<Leave>", lambda _e: self._mostrar_controles_top(False))

        ctk.CTkLabel(self.top_bar, text="⚡ FlashCopier (1.0.0)", font=ctk.CTkFont(size=13, weight="bold")).pack(side="left", padx=10)

        self.ctrl_frame = ctk.CTkFrame(self.top_bar, fg_color="transparent")
        self.ctrl_frame.pack(side="right", padx=6)
        ctk.CTkButton(self.ctrl_frame, text="◫", width=28, height=24, command=self._alternar_compactar).pack(side="left", padx=1)
        ctk.CTkButton(self.ctrl_frame, text="◧", width=28, height=24, command=self._acoplar_ventana).pack(side="left", padx=1)
        ctk.CTkButton(self.ctrl_frame, text="—", width=28, height=24, command=self._ocultar_a_bandeja).pack(side="left", padx=1)
        self.btn_max = ctk.CTkButton(self.ctrl_frame, text="□", width=28, height=24, command=self._centrar_ventana)
        if not self.compacta:
            self.btn_max.pack(side="left", padx=1)
        ctk.CTkButton(self.ctrl_frame, text="✕", width=28, height=24, fg_color="#9e2a2b", command=self._ocultar_a_bandeja).pack(side="left", padx=1)

        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.pack(fill="both", expand=True, padx=8, pady=6)

        self.panel_copia = ctk.CTkFrame(self.body, fg_color="transparent")
        f_or = ctk.CTkFrame(self.panel_copia, fg_color="transparent")
        f_or.pack(fill="x", pady=3)
        ctk.CTkEntry(f_or, textvariable=self.origen_var, placeholder_text="Origen...").pack(side="left", fill="x", expand=True, padx=(0, 4))
        ctk.CTkButton(f_or, text="Arch", width=48, command=self._elegir_archivo).pack(side="left", padx=2)
        ctk.CTkButton(f_or, text="Carp", width=48, command=self._elegir_carpeta).pack(side="left")

        f_de = ctk.CTkFrame(self.panel_copia, fg_color="transparent")
        f_de.pack(fill="x", pady=3)
        ctk.CTkEntry(f_de, textvariable=self.destino_var, placeholder_text="Destino...").pack(side="left", fill="x", expand=True, padx=(0, 4))
        ctk.CTkCheckBox(f_de, text="+Fecha", variable=self.agregar_fecha_var, width=62).pack(side="left", padx=2)
        ctk.CTkButton(f_de, text="Dest", width=48, command=self._elegir_destino).pack(side="left")

        f_op = ctk.CTkFrame(self.panel_copia, fg_color="transparent")
        f_op.pack(fill="x", pady=2)
        ctk.CTkCheckBox(f_op, text="Hasta donde quepan", variable=self.hasta_donde_quepan_var).pack(side="left")
        ctk.CTkButton(f_op, text="Guardar", width=64, command=self._guardar_cfg_msg).pack(side="right")
        self.panel_copia.pack(fill="x")

        self.dev_panel = DeviceListPanel(
            self.body,
            ocultas_set=set(self.cfg.get("unidades_ocultas", [])),
            on_new_device=self._al_detectar_unidad,
        )
        self.dev_panel.pack(fill="both", expand=True, pady=4)

        ctk.CTkLabel(self.body, textvariable=self.estado_var, anchor="w", font=ctk.CTkFont(size=11)).pack(fill="x")
        self.barra_gen = ctk.CTkProgressBar(self.body, progress_color="#9b5de5", height=10)
        self.barra_gen.pack(fill="x", pady=2)
        self.barra_gen.set(0)
        self.barra_arc = ctk.CTkProgressBar(self.body, progress_color="#00bbf9", height=10)
        self.barra_arc.pack(fill="x", pady=2)
        self.barra_arc.set(0)
        ctk.CTkLabel(self.body, textvariable=self.velocidad_var, anchor="w", font=ctk.CTkFont(size=11)).pack(fill="x")

        fb = ctk.CTkFrame(self.body, fg_color="transparent")
        fb.pack(fill="x", pady=(4, 2))
        ctk.CTkButton(fb, text="Iniciar", width=72, command=self._iniciar_copia).pack(side="left", padx=2)
        self.btn_pausa = ctk.CTkButton(fb, text="Pausar", width=72, fg_color="#5a4ae3", command=self._pausar_reanudar)
        self.btn_pausa.pack(side="left", padx=2)
        ctk.CTkButton(fb, text="Cancel", width=66, fg_color="#c92a2a", command=self._cancelar).pack(side="left", padx=2)
        self.btn_reint = ctk.CTkButton(fb, text="Reint (0)", width=74, fg_color="#2b8a3e", command=self._reintentar)
        self.btn_reint.pack(side="right", padx=2)

        bot = ctk.CTkFrame(self, height=28, fg_color="#14141f", corner_radius=0)
        bot.pack(fill="x", side="bottom")
        ctk.CTkLabel(bot, textvariable=self.ram_var, font=ctk.CTkFont(size=11)).pack(side="right", padx=10, pady=4)
        self._mostrar_controles_top(not self.compacta)

    def _mostrar_controles_top(self, visible):
        if not self.compacta or visible:
            self.ctrl_frame.pack(side="right", padx=6)
        else:
            self.ctrl_frame.pack_forget()

    def _aplicar_geometria(self):
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w = 360 if self.compacta else 620
        h = min(640, max(480, sh - 60))
        if self.acoplar_lado == "derecha":
            x = sw - w
        elif self.acoplar_lado == "izquierda":
            x = 0
        else:
            x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2 - 20)
        self.geometry(f"{w}x{h}+{x}+{y}")
        if self.compacta:
            self.btn_max.pack_forget()
        else:
            self.btn_max.pack(side="left", padx=1)

    def _alternar_compactar(self):
        self.compacta = not self.compacta
        self._guardar_config()
        self._aplicar_geometria()
        self._mostrar_controles_top(True)

    def _acoplar_ventana(self):
        self.acoplar_lado = "derecha" if self.acoplar_lado != "derecha" else "izquierda"
        self._guardar_config()
        self._aplicar_geometria()

    def _centrar_ventana(self):
        self.acoplar_lado = "ninguno"
        self._guardar_config()
        self._aplicar_geometria()

    def _iniciar_arrastre(self, event):
        self._dx, self._dy = event.x, event.y

    def _mover_ventana(self, event):
        self.acoplar_lado = "ninguno"
        x = self.winfo_x() + (event.x - self._dx)
        y = self.winfo_y() + (event.y - self._dy)
        self.geometry(f"+{x}+{y}")

    def _ocultar_a_bandeja(self):
        self.withdraw()

    def _mostrar_ventana(self):
        self.deiconify()
        self.lift()
        self.focus_force()

    def _salir_total(self):
        self._cancelar_flag = True
        self._pausa_event.set()
        self.tray.stop()
        self.destroy()

    def _al_detectar_unidad(self, dev, dat):
        if self._primera_carga_unidades:
            return
        mostrar_aviso_dispositivo(self, "Dispositivo Conectado", f"({dev}) Libre: {dat['free_gb']:.1f} GB")

    def _ciclo_unidades(self):
        self.dev_panel.refrescar_unidades()
        self._primera_carga_unidades = False
        self.after(2000, self._ciclo_unidades)

    def _guardar_cfg_msg(self):
        self._guardar_config()
        self.estado_var.set("Configuración guardada")

    def _elegir_archivo(self):
        r = filedialog.askopenfilename(title="Seleccionar archivo")
        if r:
            self.origen_var.set(r)

    def _elegir_carpeta(self):
        r = filedialog.askdirectory(title="Seleccionar carpeta")
        if r:
            self.origen_var.set(r)

    def _elegir_destino(self):
        r = filedialog.askdirectory(title="Seleccionar destino")
        if r:
            self.destino_var.set(r)
            self._guardar_config()

    def _actualizar_ram(self):
        m = psutil.virtual_memory()
        self.ram_var.set(f"{m.used/(1024**3):.1f} / {m.total/(1024**3):.1f} GB - {m.percent:.0f}% RAM")
        self.after(2000, self._actualizar_ram)

    def _pausar_reanudar(self):
        if not self._copiando:
            return
        if self._pausa_event.is_set():
            self._pausa_event.clear()
            self.btn_pausa.configure(text="Reanudar")
            self.estado_var.set("En pausa")
        else:
            self._pausa_event.set()
            self.btn_pausa.configure(text="Pausar")
            self.estado_var.set("Reanudando...")

    def _cancelar(self):
        if self._copiando:
            self._cancelar_flag = True
            self._pausa_event.set()
            self.estado_var.set("Cancelando...")

    def _destinos_activos(self):
        dests = []
        if self.destino_var.get().strip():
            dests.append(self.destino_var.get().strip())
        for dev in sorted(self.dev_panel.seleccionadas):
            if dev in self.dev_panel.conocidas:
                for p in psutil.disk_partitions(all=False):
                    if p.device == dev and p.mountpoint not in dests:
                        dests.append(p.mountpoint)
        return dests

    def _iniciar_copia(self):
        if self._copiando:
            return
        origen = self.origen_var.get().strip()
        dests = self._destinos_activos()
        if not origen or not os.path.exists(origen) or not dests:
            messagebox.showwarning("Faltan datos", "Elige origen y al menos un destino o unidad.")
            return
        self._guardar_config()
        self._fallidos = []
        self.btn_reint.configure(text="Reint (0)")
        self._cancelar_flag = False
        self._pausa_event.set()
        self._copiando = True
        threading.Thread(target=self._copiar_multi, args=(origen, dests), daemon=True).start()

    def _reintentar(self):
        if self._copiando or not self._fallidos:
            return
        lista = [(s, d) for s, d, _ in self._fallidos if os.path.exists(s)]
        self._fallidos = []
        self.btn_reint.configure(text="Reint (0)")
        if lista:
            self._cancelar_flag = False
            self._pausa_event.set()
            self._copiando = True
            threading.Thread(target=self._copiar_lista, args=(lista,), daemon=True).start()

    def _recolectar(self, origen):
        if os.path.isfile(origen):
            return [(origen, os.path.basename(origen), os.path.getsize(origen))]
        out, parent = [], os.path.dirname(origen)
        for root, _, files in os.walk(origen):
            for n in files:
                p = os.path.join(root, n)
                out.append((p, os.path.relpath(p, parent), os.path.getsize(p)))
        return out

    def _copiar_multi(self, origen, dests):
        base_archivos = self._recolectar(origen)
        pares = []
        for d_raw in dests:
            d_fin = os.path.join(d_raw, datetime.now().strftime("%Y-%m-%d")) if self.agregar_fecha_var.get() else d_raw
            os.makedirs(d_fin, exist_ok=True)
            libre = psutil.disk_usage(d_fin).free if self.hasta_donde_quepan_var.get() else float("inf")
            acc = 0
            for s, rel, tam in base_archivos:
                if acc + tam <= libre:
                    pares.append((s, os.path.join(d_fin, rel)))
                    acc += tam
        self._copiar_lista(pares)

    def _copiar_lista(self, pares):
        total = len(pares) or 1
        ini = time.time()
        cop_b = 0
        try:
            for idx, (src, dst) in enumerate(pares, start=1):
                if self._cancelar_flag:
                    break
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                tam = os.path.getsize(src) or 1
                cop_a = 0
                try:
                    with open(src, "rb") as fs, open(dst, "wb") as fd:
                        while True:
                            self._pausa_event.wait()
                            if self._cancelar_flag:
                                break
                            blk = fs.read(1048576)
                            if not blk:
                                break
                            fd.write(blk)
                            cop_a += len(blk)
                            cop_b += len(blk)
                            dt = max(time.time() - ini, 0.1)
                            vel = (cop_b / (1024 ** 2)) / dt
                            rem = int(max(tam - cop_a, 0) / max(cop_a / dt, 1.0))
                            mm, ss = divmod(rem, 60)
                            hh, mm = divmod(mm, 60)
                            self.after(0, lambda a=cop_a/tam, g=idx/total, v=vel, t=f"{v:.1f} MB/s | {hh:02d}:{mm:02d}:{ss:02d}", n=os.path.basename(src), i=idx, m=total: (
                                self.barra_arc.set(min(a, 1.0)),
                                self.barra_gen.set(min(g, 1.0)),
                                self.velocidad_var.set(t),
                                self.estado_var.set(f"Copiando ({i}/{m}): {n}"),
                            ))
                except Exception as exc:
                    self._fallidos.append((src, dst, str(exc)))
                    self.after(0, lambda c=len(self._fallidos): self.btn_reint.configure(text=f"Reint ({c})"))

            self.after(0, lambda: (
                self.barra_arc.set(1.0),
                self.barra_gen.set(1.0),
                self.velocidad_var.set("0.0 MB/s | 00:00:00"),
                self.estado_var.set("Cancelado" if self._cancelar_flag else "Finalizado"),
            ))
            if not self._cancelar_flag and self.al_finalizar_var.get() == "Cerrar Aplicación":
                self.after(300, self._salir_total)
        finally:
            self._copiando = False
            self.after(0, lambda: self.btn_pausa.configure(text="Pausar"))


if __name__ == "__main__":
    FlashCopierApp().mainloop()
