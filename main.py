import json
import os
import threading
import time
from datetime import datetime, timedelta
import customtkinter as ctk
from tkinter import filedialog, messagebox
import psutil

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


class FlashCopierApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("FlashCopier - Gestor de Copia")
        self.geometry("840x580")
        self.resizable(False, False)

        self.base_dir = os.path.dirname(os.path.abspath(__file__))
        self.historial_path = os.path.join(self.base_dir, "historial_copias.json")
        self.config_path = os.path.join(self.base_dir, "config_flashcopier.json")
        self.cfg = self._cargar_config()

        self.origen_var = ctk.StringVar(value="")
        self.destino_var = ctk.StringVar(value=self.cfg.get("carpeta_favorita", ""))
        self.etiqueta_var = ctk.StringVar(value="Personal")
        self.hasta_donde_quepan_var = ctk.BooleanVar(value=bool(self.cfg.get("hasta_donde_quepan", False)))
        self.agregar_fecha_var = ctk.BooleanVar(value=bool(self.cfg.get("agregar_fecha", False)))
        self.al_finalizar_var = ctk.StringVar(value=self.cfg.get("al_finalizar", "No hacer nada"))
        self.formato_tiempo_var = ctk.StringVar(value=self.cfg.get("formato_tiempo", "Restante"))

        self.estado_var = ctk.StringVar(value="Listo para copiar")
        self.velocidad_var = ctk.StringVar(value="0.0 MB/s | Tiempo: 00:00")
        self.ram_var = ctk.StringVar(value="RAM: --")

        self._pausa_event = threading.Event()
        self._pausa_event.set()
        self._cancelar_flag = False
        self._copiando = False
        self._fallidos = []

        self._construir_ui()
        self._actualizar_ram()

    def _cargar_config(self):
        base = {"carpeta_favorita": "", "hasta_donde_quepan": False, "agregar_fecha": False, "al_finalizar": "No hacer nada", "formato_tiempo": "Restante", "unidades_ocultas": []}
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, dict):
                        base.update(data)
            except Exception:
                pass
        return base

    def _guardar_config(self):
        self.cfg.update({"carpeta_favorita": self.destino_var.get().strip(), "hasta_donde_quepan": bool(self.hasta_donde_quepan_var.get()), "agregar_fecha": bool(self.agregar_fecha_var.get()), "al_finalizar": self.al_finalizar_var.get(), "formato_tiempo": self.formato_tiempo_var.get()})
        try:
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(self.cfg, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _construir_ui(self):
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        sidebar = ctk.CTkFrame(self, width=185, corner_radius=8)
        sidebar.grid(row=0, column=0, padx=10, pady=10, sticky="nsew")
        ctk.CTkLabel(sidebar, text="FlashCopier", font=ctk.CTkFont(size=18, weight="bold")).pack(pady=(16, 12))
        for sec in ["Copia rápida", "Unidades", "Historial", "Ajustes", "Fallidos"]:
            ctk.CTkButton(sidebar, text=sec, fg_color="transparent", hover_color="#2b2b40", anchor="w", command=lambda s=sec: self._cambiar_seccion(s)).pack(fill="x", padx=10, pady=4)

        panel = ctk.CTkFrame(self, corner_radius=8)
        panel.grid(row=0, column=1, padx=(0, 10), pady=10, sticky="nsew")
        ctk.CTkLabel(panel, text="Transferencia y Unidades", font=ctk.CTkFont(size=16, weight="bold")).pack(anchor="w", padx=18, pady=(14, 8))

        f1 = ctk.CTkFrame(panel, fg_color="transparent")
        f1.pack(fill="x", padx=18, pady=4)
        ctk.CTkLabel(f1, text="Etiqueta:", width=90, anchor="w").pack(side="left")
        ctk.CTkEntry(f1, textvariable=self.etiqueta_var).pack(side="left", fill="x", expand=True, padx=(0, 10))
        ctk.CTkCheckBox(f1, text="Hasta donde quepan", variable=self.hasta_donde_quepan_var).pack(side="right")

        f2 = ctk.CTkFrame(panel, fg_color="transparent")
        f2.pack(fill="x", padx=18, pady=5)
        ctk.CTkEntry(f2, textvariable=self.origen_var, placeholder_text="Archivo o carpeta origen...").pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(f2, text="Archivo", width=78, command=self._elegir_archivo).pack(side="left", padx=(0, 6))
        ctk.CTkButton(f2, text="Carpeta", width=78, command=self._elegir_carpeta_origen).pack(side="left")

        f3 = ctk.CTkFrame(panel, fg_color="transparent")
        f3.pack(fill="x", padx=18, pady=5)
        ctk.CTkEntry(f3, textvariable=self.destino_var, placeholder_text="Carpeta o unidad destino...").pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkCheckBox(f3, text="+Fecha", variable=self.agregar_fecha_var, width=68).pack(side="left", padx=(0, 6))
        ctk.CTkButton(f3, text="Destino", width=95, command=self._elegir_destino).pack(side="left", padx=(0, 6))
        ctk.CTkButton(f3, text="Guardar cfg", width=85, command=self._guardar_y_avisar).pack(side="left")

        f4 = ctk.CTkFrame(panel, fg_color="transparent")
        f4.pack(fill="x", padx=18, pady=4)
        ctk.CTkLabel(f4, text="Al finalizar:", width=90, anchor="w").pack(side="left")
        ctk.CTkOptionMenu(f4, variable=self.al_finalizar_var, values=["No hacer nada", "Cerrar Aplicación"], width=165).pack(side="left", padx=(0, 14))
        ctk.CTkLabel(f4, text="Tiempo:", width=60, anchor="w").pack(side="left")
        ctk.CTkOptionMenu(f4, variable=self.formato_tiempo_var, values=["Restante", "Hora que Finaliza"], width=165).pack(side="right")

        self.info_box = ctk.CTkTextbox(panel, height=130)
        self.info_box.pack(fill="x", padx=18, pady=(8, 6))
        self._listar_unidades()

        ctk.CTkLabel(panel, textvariable=self.estado_var, anchor="w").pack(fill="x", padx=18, pady=(6, 2))
        self.barra_general = ctk.CTkProgressBar(panel, progress_color="#9b5de5")
        self.barra_general.pack(fill="x", padx=18, pady=4)
        self.barra_general.set(0)
        self.barra_archivo = ctk.CTkProgressBar(panel, progress_color="#00bbf9")
        self.barra_archivo.pack(fill="x", padx=18, pady=4)
        self.barra_archivo.set(0)

        ctk.CTkLabel(panel, textvariable=self.velocidad_var, anchor="w").pack(fill="x", padx=18, pady=(6, 4))

        fb = ctk.CTkFrame(panel, fg_color="transparent")
        fb.pack(fill="x", padx=18, pady=(6, 12))
        self.btn_iniciar = ctk.CTkButton(fb, text="Iniciar Copia", width=120, command=self._iniciar_copia)
        self.btn_iniciar.pack(side="left", padx=(0, 6))
        self.btn_pausar = ctk.CTkButton(fb, text="Pausar", width=95, fg_color="#5a4ae3", command=self._alternar_pausa)
        self.btn_pausar.pack(side="left", padx=(0, 6))
        self.btn_cancelar = ctk.CTkButton(fb, text="Cancelar", width=95, fg_color="#c92a2a", hover_color="#a61e1e", command=self._cancelar_copia)
        self.btn_cancelar.pack(side="left", padx=(0, 6))
        self.btn_reintentar = ctk.CTkButton(fb, text="Reintentar (0)", width=125, fg_color="#2b8a3e", hover_color="#237032", command=self._reintentar_fallidos)
        self.btn_reintentar.pack(side="right")

        bot = ctk.CTkFrame(self, height=34, corner_radius=6)
        bot.grid(row=1, column=0, columnspan=2, padx=10, pady=(0, 10), sticky="ew")
        ctk.CTkLabel(bot, textvariable=self.ram_var).pack(side="right", padx=14, pady=6)

    def _guardar_y_avisar(self):
        self._guardar_config()
        self.estado_var.set("Configuración guardada")

    def _cambiar_seccion(self, seccion):
        self.estado_var.set(f"Sección: {seccion}")
        if seccion == "Fallidos":
            self._mostrar_fallidos()
        elif seccion == "Historial":
            self._mostrar_historial()
        elif seccion == "Ajustes":
            self._mostrar_resumen_ajustes()
        else:
            self._listar_unidades()

    def _mostrar_resumen_ajustes(self):
        self._guardar_config()
        self.info_box.delete("1.0", "end")
        for k, v in [("Carpeta favorita", self.cfg.get("carpeta_favorita") or "Ninguna"), ("Hasta donde quepan", self.cfg.get("hasta_donde_quepan")), ("Agregar fecha", self.cfg.get("agregar_fecha")), ("Al finalizar", self.cfg.get("al_finalizar")), ("Tiempo", self.cfg.get("formato_tiempo"))]:
            self.info_box.insert("end", f"• {k}: {v}\n")

    def _listar_unidades(self):
        self.info_box.delete("1.0", "end")
        self.info_box.insert("end", "Unidades detectadas:\n")
        ocultas = set(self.cfg.get("unidades_ocultas", []))
        for part in psutil.disk_partitions(all=False):
            if part.device in ocultas:
                continue
            try:
                uso = psutil.disk_usage(part.mountpoint)
                self.info_box.insert("end", f"• {part.device} [{part.fstype or 'N/A'}] -> {uso.used/(1024**3):.1f} / {uso.total/(1024**3):.1f} GB ({uso.percent}%) | Libre: {uso.free/(1024**3):.1f} GB\n")
            except PermissionError:
                self.info_box.insert("end", f"• {part.device} (Sin acceso)\n")

    def _cargar_historial(self):
        if not os.path.exists(self.historial_path):
            return []
        try:
            with open(self.historial_path, "r", encoding="utf-8") as f:
                d = json.load(f)
                return d if isinstance(d, list) else []
        except Exception:
            return []

    def _guardar_registro_copia(self, etiqueta, origen, destino, ok, b_ok, fail_c):
        regs = self._cargar_historial()
        regs.insert(0, {"fecha": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "etiqueta": etiqueta or "Personal", "origen": origen, "destino": destino, "archivos": ok, "mb": round(b_ok / (1024 ** 2), 2), "fallidos": fail_c})
        try:
            with open(self.historial_path, "w", encoding="utf-8") as f:
                json.dump(regs[:200], f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _mostrar_historial(self):
        self.info_box.delete("1.0", "end")
        regs = self._cargar_historial()
        if not regs:
            self.info_box.insert("end", "Sin copias en el historial.\n")
            return
        for r in regs[:25]:
            self.info_box.insert("end", f"• [{r.get('fecha')}] {r.get('etiqueta')} -> {r.get('archivos')} arch. ({r.get('mb')} MB) | Fallidos: {r.get('fallidos')}\n")

    def _mostrar_fallidos(self):
        self.info_box.delete("1.0", "end")
        if not self._fallidos:
            self.info_box.insert("end", "Sin archivos fallidos.\n")
            return
        for _, rel, mot in self._fallidos:
            self.info_box.insert("end", f"• {rel} -> {mot}\n")

    def _actualizar_boton_fallidos(self):
        self.btn_reintentar.configure(text=f"Reintentar ({len(self._fallidos)})")

    def _elegir_archivo(self):
        r = filedialog.askopenfilename(title="Seleccionar archivo de origen")
        if r:
            self.origen_var.set(r)

    def _elegir_carpeta_origen(self):
        r = filedialog.askdirectory(title="Seleccionar carpeta de origen")
        if r:
            self.origen_var.set(r)

    def _elegir_destino(self):
        r = filedialog.askdirectory(title="Seleccionar carpeta o unidad de destino")
        if r:
            self.destino_var.set(r)
            self._guardar_config()

    def _actualizar_ram(self):
        m = psutil.virtual_memory()
        self.ram_var.set(f"{m.used/(1024**3):.1f} / {m.total/(1024**3):.1f} GB - {m.percent:.0f}% RAM")
        self.after(2000, self._actualizar_ram)

    def _alternar_pausa(self):
        if not self._copiando:
            return
        if self._pausa_event.is_set():
            self._pausa_event.clear()
            self.btn_pausar.configure(text="Reanudar")
            self.estado_var.set("Copia en pausa")
        else:
            self._pausa_event.set()
            self.btn_pausar.configure(text="Pausar")
            self.estado_var.set("Reanudando copia...")

    def _cancelar_copia(self):
        if self._copiando:
            self._cancelar_flag = True
            self._pausa_event.set()
            self.estado_var.set("Cancelando copia...")

    def _filtrar_por_espacio(self, archivos, destino):
        if not self.hasta_donde_quepan_var.get():
            return archivos
        try:
            libre = psutil.disk_usage(destino).free
        except Exception:
            return archivos
        sel, acc = [], 0
        for s, r, t in archivos:
            if acc + t <= libre:
                sel.append((s, r, t))
                acc += t
        return sel

    def _resolver_destino_final(self, base):
        return os.path.join(base, datetime.now().strftime("%Y-%m-%d")) if self.agregar_fecha_var.get() else base

    def _formatear_tiempo(self, seg):
        if self.formato_tiempo_var.get() == "Hora que Finaliza":
            return f"Fin: {(datetime.now() + timedelta(seconds=max(seg, 0))).strftime('%H:%M:%S')}"
        mm, ss = divmod(max(seg, 0), 60)
        return f"{mm:02d}:{ss:02d}"

    def _iniciar_copia(self):
        if self._copiando:
            messagebox.showinfo("En progreso", "Ya hay una copia en ejecución.")
            return
        origen, dest_raw = self.origen_var.get().strip(), self.destino_var.get().strip()
        if not origen or not os.path.exists(origen):
            messagebox.showwarning("Origen inválido", "Selecciona un archivo o carpeta válido.")
            return
        if not dest_raw:
            messagebox.showwarning("Destino inválido", "Selecciona una carpeta de destino.")
            return
        self._guardar_config()
        destino = self._resolver_destino_final(dest_raw)
        os.makedirs(destino, exist_ok=True)
        self._fallidos = []
        self._actualizar_boton_fallidos()
        archivos = self._filtrar_por_espacio(self._recolectar_archivos(origen), destino)
        if not archivos:
            messagebox.showwarning("Sin espacio", "No hay espacio libre suficiente.")
            return
        self._lanzar_hilo_copia(archivos, destino, origen, self.etiqueta_var.get().strip())

    def _reintentar_fallidos(self):
        if self._copiando or not self._fallidos:
            return
        dest_raw = self.destino_var.get().strip()
        if not dest_raw:
            return
        destino = self._resolver_destino_final(dest_raw)
        os.makedirs(destino, exist_ok=True)
        lista = [(s, r, os.path.getsize(s)) for s, r, _ in self._fallidos if os.path.exists(s)]
        self._fallidos = []
        self._actualizar_boton_fallidos()
        if lista:
            self._lanzar_hilo_copia(lista, destino, self.origen_var.get().strip(), self.etiqueta_var.get().strip())

    def _lanzar_hilo_copia(self, archivos, destino, origen, etiqueta):
        self._cancelar_flag = False
        self._pausa_event.set()
        self._copiando = True
        self.btn_pausar.configure(text="Pausar")
        threading.Thread(target=self._copiar, args=(archivos, destino, origen, etiqueta), daemon=True).start()

    def _recolectar_archivos(self, origen):
        if os.path.isfile(origen):
            return [(origen, os.path.basename(origen), os.path.getsize(origen))]
        out, parent = [], os.path.dirname(origen)
        for root, _, files in os.walk(origen):
            for n in files:
                p = os.path.join(root, n)
                out.append((p, os.path.relpath(p, parent), os.path.getsize(p)))
        return out

    def _limpiar_carpetas_vacias(self, carpetas, destino):
        for c in sorted(carpetas, key=len, reverse=True):
            if os.path.abspath(c) != os.path.abspath(destino):
                try:
                    if os.path.isdir(c) and not os.listdir(c):
                        os.rmdir(c)
                except OSError:
                    pass

    def _copiar(self, archivos, destino, origen, etiqueta):
        tot_b = sum(t for _, _, t in archivos) or 1
        cop_tot = ok_c = 0
        ini = time.time()
        creadas = set()
        try:
            for idx, (src, rel, tam) in enumerate(archivos, start=1):
                if self._cancelar_flag:
                    break
                dst = os.path.join(destino, rel)
                c_dst = os.path.dirname(dst)
                if c_dst and not os.path.exists(c_dst):
                    os.makedirs(c_dst, exist_ok=True)
                    creadas.add(c_dst)
                cop_a = 0
                t_seg = tam or 1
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
                            cop_tot += len(blk)
                            dt = max(time.time() - ini, 0.1)
                            vel = (cop_tot / (1024 ** 2)) / dt
                            rem_s = int(max(tot_b - cop_tot, 0) / max(cop_tot / dt, 1.0))
                            self.after(0, lambda a=cop_a/t_seg, g=cop_tot/tot_b, v=vel, tt=f"{v:.1f} MB/s | {self._formatear_tiempo(rem_s)}", n=os.path.basename(src), i=idx, m=len(archivos): (self.barra_archivo.set(min(a, 1.0)), self.barra_general.set(min(g, 1.0)), self.velocidad_var.set(tt), self.estado_var.set(f"Copiando ({i}/{m}): {n}")))
                    if not self._cancelar_flag:
                        ok_c += 1
                except Exception as exc:
                    self._fallidos.append((src, rel, str(exc)))
                    self.after(0, self._actualizar_boton_fallidos)

            if self._cancelar_flag:
                self._limpiar_carpetas_vacias(creadas, destino)
                self.after(0, lambda: (self.velocidad_var.set("0.0 MB/s | Tiempo: 00:00"), self.estado_var.set("Copia cancelada (carpetas vacías limpiadas)")))
            else:
                self._guardar_registro_copia(etiqueta, origen, destino, ok_c, cop_tot, len(self._fallidos))
                fin_act = self.al_finalizar_var.get()
                self.after(0, lambda fa=fin_act: (self.barra_archivo.set(1.0), self.barra_general.set(1.0), self.velocidad_var.set("0.0 MB/s | Listo"), self.estado_var.set("Finalizado"), self._listar_unidades(), self.destroy() if fa == "Cerrar Aplicación" else None))
        finally:
            self._copiando = False
            self.after(0, lambda: self.btn_pausar.configure(text="Pausar"))


if __name__ == "__main__":
    FlashCopierApp().mainloop()
