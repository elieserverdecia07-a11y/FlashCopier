import customtkinter as ctk
import psutil


class DeviceListPanel(ctk.CTkFrame):
    def __init__(self, master, ocultas_set, on_selection_change=None, on_new_device=None, **kwargs):
        super().__init__(master, **kwargs)
        self.ocultas_set = ocultas_set
        self.on_selection_change = on_selection_change
        self.on_new_device = on_new_device
        self.mostrar_ocultas = False
        self.mostrar_detalles = False
        self.seleccionadas = set()
        self.conocidas = set()
        self.tarjetas = {}

        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=8, pady=(6, 4))

        self.lbl_contador = ctk.CTkLabel(top, text="0/0", font=ctk.CTkFont(size=13, weight="bold"))
        self.lbl_contador.pack(side="right", padx=(6, 0))

        ctk.CTkButton(top, text="Sel/Desel", width=74, command=self.toggle_seleccion_todas).pack(side="right", padx=2)
        ctk.CTkButton(top, text="Detalles", width=68, command=self.toggle_detalles).pack(side="right", padx=2)
        ctk.CTkButton(top, text="Ocultos", width=68, command=self.toggle_ocultas).pack(side="right", padx=2)

        self.scroll = ctk.CTkScrollableFrame(self, height=145, fg_color="#181824")
        self.scroll.pack(fill="both", expand=True, padx=8, pady=(0, 6))

    def toggle_ocultas(self):
        self.mostrar_ocultas = not self.mostrar_ocultas
        self.refrescar_unidades()

    def toggle_detalles(self):
        self.mostrar_detalles = not self.mostrar_detalles
        self.refrescar_unidades()

    def toggle_seleccion_todas(self):
        visibles = list(self.tarjetas.keys())
        if not visibles:
            return
        if all(d in self.seleccionadas for d in visibles):
            for d in visibles:
                self.seleccionadas.discard(d)
        else:
            for d in visibles:
                self.seleccionadas.add(d)
        self._actualizar_checkboxes_y_contador()

    def _on_check_toggle(self, device, var):
        if var.get():
            self.seleccionadas.add(device)
        else:
            self.seleccionadas.discard(device)
        self._actualizar_contador()
        if self.on_selection_change:
            self.on_selection_change(sorted(self.seleccionadas))

    def _actualizar_checkboxes_y_contador(self):
        for dev, info in self.tarjetas.items():
            info["var"].set(dev in self.seleccionadas)
        self._actualizar_contador()
        if self.on_selection_change:
            self.on_selection_change(sorted(self.seleccionadas))

    def _actualizar_contador(self):
        visibles = set(self.tarjetas.keys())
        sel_visibles = len(self.seleccionadas.intersection(visibles))
        self.lbl_contador.configure(text=f"{sel_visibles}/{len(visibles)}")

    def refrescar_unidades(self):
        actuales = {}
        for part in psutil.disk_partitions(all=False):
            dev = part.device
            if not dev:
                continue
            if (dev in self.ocultas_set) and not self.mostrar_ocultas:
                continue
            try:
                uso = psutil.disk_usage(part.mountpoint)
                actuales[dev] = {
                    "mount": part.mountpoint,
                    "fstype": part.fstype or "N/A",
                    "used_gb": uso.used / (1024 ** 3),
                    "total_gb": uso.total / (1024 ** 3),
                    "free_gb": uso.free / (1024 ** 3),
                    "pct": uso.percent,
                }
            except PermissionError:
                actuales[dev] = {
                    "mount": part.mountpoint,
                    "fstype": part.fstype or "N/A",
                    "used_gb": 0.0,
                    "total_gb": 0.0,
                    "free_gb": 0.0,
                    "pct": 0.0,
                }

        for dev in actuales:
            if dev not in self.conocidas:
                self.conocidas.add(dev)
                if self.on_new_device:
                    self.on_new_device(dev, actuales[dev])

        for child in self.scroll.winfo_children():
            child.destroy()
        self.tarjetas.clear()

        for dev, dat in actuales.items():
            card = ctk.CTkFrame(self.scroll, fg_color="#252536", corner_radius=6)
            card.pack(fill="x", padx=4, pady=3)

            var = ctk.BooleanVar(value=(dev in self.seleccionadas))
            chk = ctk.CTkCheckBox(
                card,
                text=f"{dev}  {dat['used_gb']:.1f} GB / {dat['total_gb']:.1f} GB",
                variable=var,
                command=lambda d=dev, v=var: self._on_check_toggle(d, v),
            )
            chk.pack(side="left", padx=8, pady=6)

            lbl_estado = ctk.CTkLabel(card, text=f"0 MB/s  00:00:00  {dat['pct']:.0f}%", font=ctk.CTkFont(size=11))
            lbl_estado.pack(side="right", padx=10)

            if self.mostrar_detalles:
                det = ctk.CTkLabel(
                    self.scroll,
                    text=f"   Ruta: {dat['mount']} | Sistema: {dat['fstype']} | Libre: {dat['free_gb']:.1f} GB",
                    font=ctk.CTkFont(size=11),
                    text_color="#b8b8d1",
                )
                det.pack(anchor="w", padx=12)

            self.tarjetas[dev] = {"var": var, "estado": lbl_estado}

        self._actualizar_contador()
