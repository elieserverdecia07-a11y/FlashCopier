import os
import threading
from PIL import Image, ImageDraw
import pystray


def _crear_imagen_icono():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    for rel in ("assets/icon.png", "assets/icon.ico", "icon.png", "icon.ico"):
        ruta = os.path.join(base_dir, rel)
        if os.path.exists(ruta):
            try:
                return Image.open(ruta).convert("RGBA")
            except Exception:
                pass

    img = Image.new("RGBA", (64, 64), (24, 24, 36, 255))
    draw = ImageDraw.Draw(img)
    draw.ellipse((8, 8, 56, 56), fill=(37, 99, 235, 255), outline=(147, 197, 253, 255), width=2)
    draw.polygon([(22, 18), (44, 18), (33, 34), (43, 34), (21, 48), (28, 34), (19, 34)], fill=(255, 255, 255, 255))
    return img


class SystemTrayManager:
    def __init__(self, on_show, on_quit, title="FlashCopier"):
        self.on_show = on_show
        self.on_quit = on_quit
        self.title = title
        self._icon = None
        self._thread = None

    def start(self):
        if self._icon is not None:
            return
        menu = pystray.Menu(
            pystray.MenuItem("Mostrar / Enfocar", self._handle_show, default=True),
            pystray.MenuItem("Salir", self._handle_quit),
        )
        self._icon = pystray.Icon("FlashCopier", _crear_imagen_icono(), self.title, menu)
        self._thread = threading.Thread(target=self._icon.run, daemon=True)
        self._thread.start()

    def _handle_show(self, icon, item):
        if self.on_show:
            self.on_show()

    def _handle_quit(self, icon, item):
        self.stop()
        if self.on_quit:
            self.on_quit()

    def stop(self):
        if self._icon is not None:
            try:
                self._icon.stop()
            except Exception:
                pass
            self._icon = None
