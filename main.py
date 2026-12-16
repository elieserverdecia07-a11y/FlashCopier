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
        base = {
            "carpeta_favorita": "",
            "hasta_donde_quepan": False,
            "agregar_fecha": False,
            "al_finalizar": "No hacer nada",
            "formato_tiempo": "Restante",
            "unidades_ocultas": [],
        }
        if not os.path.exists(self.config_path):
            return base
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    base.update(data)
        except Exception:
            pass
        return base

    def _guardar_config(self):
        self.cfg["carpeta_favorita"] = self.destino_var.get().strip()
        self.cfg["hasta_donde_quepan"] = bool(self.hasta_donde_quepan_var.get())
        self.cfg["agregar_fecha"] = bool(self.agregar_fecha_var.get())
        self.cfg["al_finalizar"] = self.al_finalizar_var.get()
        self.cfg["formato_tiempo"] = self.formato_tiempo_var.get()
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

        ctk.CTkLabel(
            sidebar,
            text="FlashCopier",
            font=ctk.CTkFont(size=18, weight="bold"),
        ).pack(pady=(16, 12))

        for seccion in ["Copia rápida", "Unidades", "Historial", "Ajustes", "Fallidos"]:
            btn = ctk.CTkButton(
                sidebar,
                text=seccion,
                fg_color="transparent",
                hover_color="#2b2b40",
                anchor="w",
                command=lambda s=seccion: self._cambiar_seccion(s),
            )
            btn.pack(fill="x", padx=10, pady=4)

        main_panel = ctk.CTkFrame(self, corner_radius=8)
        main_panel.grid(row=0, column=1, padx=(0, 10), pady=10, sticky="nsew")

        ctk.CTkLabel(
            main_panel,
            text="Transferencia y Unidades",
            font=ctk.CTkFont(size=16, weight="bold"),
        ).pack(anchor="w", padx=18, pady=(14, 8))

        fila_etiqueta = ctk.CTkFrame(main_panel, fg_color="transparent")
        fila_etiqueta.pack(fill="x", padx=18, pady=4)
        ctk.CTkLabel(fila_etiqueta, text="Etiqueta:", width=90, anchor="w").pack(side="left")
        ctk.CTkEntry(fila_etiqueta, textvariable=self.etiqueta_var, placeholder_text="Ej. Respaldo, USB...").pack(
            side="left", fill="x", expand=True, padx=(0, 10)
        )
        ctk.CTkCheckBox(fila_etiqueta, text="Hasta donde quepan", variable=self.hasta_donde_quepan_var).pack(side="right")

        fila_origen = ctk.CTkFrame(main_panel, fg_color="transparent")
        fila_origen.pack(fill="x", padx=18, pady=5)
        ctk.CTkEntry(
            fila_origen,
            textvariable=self.origen_var,
            placeholder_text="Selecciona archivo o carpeta de origen...",
        ).pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(fila_origen, text="Archivo", width=78, command=self._elegir_archivo).pack(side="left", padx=(0, 6))
        ctk.CTkButton(fila_origen, text="Carpeta", width=78, command=self._elegir_carpeta_origen).pack(side="left")

        fila_destino = ctk.CTkFrame(main_panel, fg_color="transparent")
        fila_destino.pack(fill="x", padx=18, pady=5)
        ctk.CTkEntry(
            fila_destino,
            textvariable=self.destino_var,
            placeholder_text="Selecciona carpeta o unidad de destino...",
        ).pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkCheckBox(fila_destino, text="+Fecha", variable=self.agregar_fecha_var, width=68).pack(side="left", padx=(0, 6))
        ctk.CTkButton(fila_destino, text="Destino", width=95, command=self._elegir_destino).pack(side="left", padx=(0, 6))
        ctk.CTkButton(fila_destino, text="Guardar cfg", width=85, command=self._guardar_y_avisar).pack(side="left")

        fila_extra = ctk.CTkFrame(main_panel, fg_color="transparent")
        fila_extra.pack(fill="x", padx=18, pady=4)
        ctk.CTkLabel(fila_extra, text="Al finalizar:", width=90, anchor="w").pack(side="left")
        ctk.CTkOptionMenu(
            fila_extra,
            variable=self.al_finalizar_var,
            values=["No hacer nada", "Cerrar Aplicación"],
            width=165,
        ).pack(side="left", padx=(0, 14))
        ctk.CTkLabel(fila_extra, text="Tiempo:", width=60, anchor="w").pack(side="left")
        ctk.CTkOptionMenu(
            fila_extra,
            variable=self.formato_tiempo_var,
            values=["Restante", "Hora que Finaliza"],
            width=165,
        ).pack(side="right")

        self.info_box = ctk.CTkTextbox(main_panel, height=130)
        self.info_box.pack(fill="x", padx=18, pady=(8, 6))
        self._listar_unidades()

        ctk.CTkLabel(main_panel, textvariable=self.estado_var, anchor="w").pack(fill="x", padx=18, pady=(6, 2))
        self.barra_general = ctk.CTkProgressBar(main_panel, progress_color="#9b5de5")
        self.barra_general.pack(fill="x", padx=18, pady=4)
        self.barra_general.set(0)

        self.barra_archivo = ctk.CTkProgressBar(main_panel, progress_color="#00bbf9")
        self.barra_archivo.pack(fill="x", padx=18, pady=4)
        self.barra_archivo.set(0)

        fila_metricas = ctk.CTkFrame(main_panel, fg_color="transparent")
        fila_metricas.pack(fill="x", padx=18, pady=(6, 4))
        ctk.CTkLabel(fila_metricas, textvariable=self.velocidad_var).pack(side="left")

        fila_botones = ctk.CTkFrame(main_panel, fg_color="transparent")
        fila_botones.pack(fill="x", padx=18, pady=(6, 12))

        self.btn_iniciar = ctk.CTkButton(fila_botones, text="Iniciar Copia", width=120, command=self._iniciar_copia)
        self.btn_iniciar.pack(side="left", padx=(0, 6))

        self.btn_pausar = ctk.CTkButton(fila_botones, text="Pausar", width=95, fg_color="#5a4ae3", command=self._alternar_pausa)
        self.btn_pausar.pack(side="left", padx=(0, 6))

        self.btn_cancelar = ctk.CTkButton(fila_botones, text="Cancelar", width=95, fg_color="#c92a2a", hover_color="#a61e1e", command=self._cancelar_copia)
        self.btn_cancelar.pack(side="left", padx=(0, 6))

        self.btn_reintentar = ctk.CTkButton(fila_botones, text="Reintentar (0)", width=125, fg_color="#2b8a3e", hover_color="#237032", command=self._reintentar_fallidos)
        self.btn_reintentar.pack(side="right")

        bottom_bar = ctk.CTkFrame(self, height=34, corner_radius=6)
        bottom_bar.grid(row=1, column=0, columnspan=2, padx=10, pady=(0, 10), sticky="ew")
        ctk.CTkLabel(bottom_bar, textvariable=self.ram_var).pack(side="right", padx=14, pady=6)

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
        self.info_box.insert("end", "Ajustes activos:\n")
        self.info_box.insert("end", f"• Carpeta favorita / destino guardado: {self.cfg.get('carpeta_favorita') or 'Ninguna'}\n")
        self.info_box.insert("end", f"• Copiar hasta donde quepan: {'Sí' if self.cfg.get('hasta_donde_quepan') else 'No'}\n")
        self.info_box.insert("end", f"• Agregar fecha al destino: {'Sí' if self.cfg.get('agregar_fecha') else 'No'}\n")
        self.info_box.insert("end", f"• Al finalizar copias: {self.cfg.get('al_finalizar')}\n")
        self.info_box.insert("end", f"• Formato de tiempo: {self.cfg.get('formato_tiempo')}\n")

    def _listar_unidades(self):
        self.info_box.delete("1.0", "end")
        self.info_box.insert("end", "Unidades detectadas:\n")
        ocultas = set(self.cfg.get("unidades_ocultas", []))
        for part in psutil.disk_partitions(all=False):
            if part.device in ocultas:
                continue
            try:
                uso = psutil.disk_usage(part.mountpoint)
                usado_gb = uso.used / (1024 ** 3)
                total_gb = uso.total / (1024 ** 3)
                libre_gb = uso.free / (1024 ** 3)
                self.info_box.insert(
                    "end",
                    f"• {part.device} [{part.fstype or 'N/A'}] -> {usado_gb:.1f} GB / {total_gb:.1f} GB ({uso.percent}%) | Libre: {libre_gb:.1f} GB\n",
                )
            except PermissionError:
                self.info_box.insert("end", f"• {part.device} (Sin acceso de lectura)\n")

    def _cargar_historial(self):
        if not os.path.exists(self.historial_path):
            return []
        try:
            with open(self.historial_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, list) else []
        except Exception:
            return []

    def _guardar_registro_copia(self, etiqueta, origen, destino, archivos_ok, bytes_ok, fallidos_count):
        registros = self._cargar_historial()
        registros.insert(
            0,
            {
                "fecha": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "etiqueta": etiqueta or "Personal",
                "origen": origen,
                "destino": destino,
                "archivos": archivos_ok,
                "mb": round(bytes_ok / (1024 ** 2), 2),
                "fallidos": fallidos_count,
            },
        )
        try:
            with open(self.historial_path, "w", encoding="utf-8") as f:
                json.dump(registros[:200], f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _mostrar_historial(self):
        self.info_box.delete("1.0", "end")
        registros = self._cargar_historial()
        if not registros:
            self.info_box.insert("end", "Aún no hay copias registradas en el historial.\n")
            return
        self.info_box.insert("end", f"Historial ({len(registros)} registros):\n")
        for r in registros[:25]:
            self.info_box.insert(
                "end",
                f"• [{r.get('fecha')}] {r.get('etiqueta', 'Personal')} -> {r.get('archivos')} arch. ({r.get('mb')} MB) | Fallidos: {r.get('fallidos')} | Destino: {r.get('destino')}\n",
            )

    def _mostrar_fallidos(self):
        self.info_box.delete("1.0", "end")
        if not self._fallidos:
            self.info_box.insert("end", "No hay archivos fallidos registrados.\n")
            return
        self.info_box.insert("end", f"Archivos fallidos ({len(self._fallidos)}):\n")
        for _, rel, motivo in self._fallidos:
            self.info_box.insert("end", f"• {rel} -> {motivo}\n")

    def _actualizar_boton_fallidos(self):
        self.btn_reintentar.configure(text=f"Reintentar ({len(self._fallidos)})")

    def _elegir_archivo(self):
        ruta = filedialog.askopenfilename(title="Seleccionar archivo de origen")
        if ruta:
            self.origen_var.set(ruta)

    def _elegir_carpeta_origen(self):
        ruta = filedialog.askdirectory(title="Seleccionar carpeta de origen")
        if ruta:
            self.origen_var.set(ruta)

    def _elegir_destino(self):
        ruta = filedialog.askdirectory(title="Seleccionar carpeta o unidad de destino")
        if ruta:
            self.destino_var.set(ruta)
            self._guardar_config()

    def _actualizar_ram(self):
        mem = psutil.virtual_memory()
        usada_gb = mem.used / (1024 ** 3)
        total_gb = mem.total / (1024 ** 3)
        self.ram_var.set(f"{usada_gb:.1f} / {total_gb:.1f} GB - {mem.percent:.0f}% RAM")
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
        if not self._copiando:
            return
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
        seleccionados = []
        acumulado = 0
        for src, rel, tam in archivos:
            if acumulado + tam <= libre:
                seleccionados.append((src, rel, tam))
                acumulado += tam
        return seleccionados

    def _resolver_destino_final(self, destino_base):
        if self.agregar_fecha_var.get():
            fecha_str = datetime.now().strftime("%Y-%m-%d")
            return os.path.join(destino_base, fecha_str)
        return destino_base

    def _formatear_tiempo(self, seg_restantes):
        if self.formato_tiempo_var.get() == "Hora que Finaliza":
            hora_fin = datetime.now() + timedelta(seconds=max(seg_restantes, 0))
            return f"Fin: {hora_fin.strftime('%H:%M:%S')}"
        mm, ss = divmod(max(seg_restantes, 0), 60)
        return f"{mm:02d}:{ss:02d}"

    def _iniciar_copia(self):
        if self._copiando:
            messagebox.showinfo("En progreso", "Ya hay una copia en ejecución.")
            return
        origen = self.origen_var.get().strip()
        destino_raw = self.destino_var.get().strip()
        if not origen or not os.path.exists(origen):
            messagebox.showwarning("Origen inválido", "Selecciona un archivo o carpeta de origen válido.")
            return
        if not destino_raw:
            messagebox.showwarning("Destino inválido", "Selecciona una carpeta de destino.")
            return

        self._guardar_config()
        destino = self._resolver_destino_final(destino_raw)
        os.makedirs(destino, exist_ok=True)
        self._fallidos = []
        self._actualizar_boton_fallidos()
        archivos = self._recolectar_archivos(origen)
        archivos = self._filtrar_por_espacio(archivos, destino)
        if not archivos:
            messagebox.showwarning("Sin espacio", "No hay espacio libre suficiente para copiar archivos.")
            return
        self._lanzar_hilo_copia(archivos, destino, origen, self.etiqueta_var.get().strip())

    def _reintentar_fallidos(self):
        if self._copiando or not self._fallidos:
            return
        destino_raw = self.destino_var.get().strip()
        if not destino_raw:
            messagebox.showwarning("Destino inválido", "Selecciona una carpeta de destino para reintentar.")
            return
        destino = self._resolver_destino_final(destino_raw)
        os.makedirs(destino, exist_ok=True)
        reintentar_lista = [(src, rel, os.path.getsize(src)) for src, rel, _ in self._fallidos if os.path.exists(src)]
        self._fallidos = []
        self._actualizar_boton_fallidos()
        if not reintentar_lista:
            messagebox.showinfo("Sin archivos", "Ninguno de los archivos fallidos existe ya en el origen.")
            return
        self._lanzar_hilo_copia(reintentar_lista, destino, self.origen_var.get().strip(), self.etiqueta_var.get().strip())

    def _lanzar_hilo_copia(self, archivos, destino, origen, etiqueta):
        self._cancelar_flag = False
        self._pausa_event.set()
        self._copiando = True
        self.btn_pausar.configure(text="Pausar")
        threading.Thread(target=self._copiar, args=(archivos, destino, origen, etiqueta), daemon=True).start()

    def _recolectar_archivos(self, origen):
        if os.path.isfile(origen):
            return [(origen, os.path.basename(origen), os.path.getsize(origen))]
        archivos = []
        base_parent = os.path.dirname(origen)
        for root, _, files in os.walk(origen):
            for nombre in files:
                ruta_completa = os.path.join(root, nombre)
                rel = os.path.relpath(ruta_completa, base_parent)
                archivos.append((ruta_completa, rel, os.path.getsize(ruta_completa)))
        return archivos

    def _limpiar_carpetas_vacias(self, carpetas_creadas, destino):
        for carpeta in sorted(carpetas_creadas, key=len, reverse=True):
            if os.path.abspath(carpeta) == os.path.abspath(destino):
                continue
            try:
                if os.path.isdir(carpeta) and not os.listdir(carpeta):
                    os.rmdir(carpeta)
            except OSError:
                pass

    def _copiar(self, archivos, destino, origen, etiqueta):
        total_bytes = sum(t for _, _, t in archivos) or 1
        copiados_total = 0
        archivos_ok = 0
        inicio = time.time()
        chunk_size = 1024 * 1024
        carpetas_creadas = set()

        try:
            for idx, (src, rel, tam) in enumerate(archivos, start=1):
                if self._cancelar_flag:
                    break

                dst = os.path.join(destino, rel)
                carpeta_dst = os.path.dirname(dst)
                if carpeta_dst and not os.path.exists(carpeta_dst):
                    os.makedirs(carpeta_dst, exist_ok=True)
                    carpetas_creadas.add(carpeta_dst)

                copiado_archivo = 0
                tam_seguro = tam or 1

                try:
                    with open(src, "rb") as f_src, open(dst, "wb") as f_dst:
                        while True:
                            self._pausa_event.wait()
        EOF
