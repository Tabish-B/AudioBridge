"""Shared asset paths and the multi-resolution application icon."""

import json
import sys
from pathlib import Path

from PySide6.QtCore import QSize
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPixmap

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
ASSET_DIR = ROOT / "assets"
ICON_SET = ASSET_DIR / "icons" / "AppIcon.appiconset"


def configure_application_font(app):
    font = QFont()
    if sys.platform == "darwin":
        font.setFamilies(
            ["Helvetica Neue", "Kohinoor Devanagari", "Arial Unicode MS", "Apple Color Emoji"]
        )
    else:
        font = QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont)
    app.setFont(font)


def application_icon():
    """Load the pre-rendered icon sizes without resizing or masking their edges."""
    icon = QIcon()
    catalog = json.loads((ICON_SET / "Contents.json").read_text())
    for entry in catalog["images"]:
        icon_path = ICON_SET / entry["filename"]
        if not icon_path.is_file():
            continue
        pixmap = QPixmap(str(icon_path))
        # Keep small window thumbnails out of the macOS Dock icon.
        if sys.platform == "darwin" and pixmap.width() < 128:
            continue
        pixmap.setDevicePixelRatio(float(entry["scale"].removesuffix("x")))
        icon.addPixmap(pixmap)
    if icon.isNull():
        fallback_icon = ASSET_DIR / "icons" / "AudioBridge.ico"
        if fallback_icon.is_file():
            icon = QIcon(str(fallback_icon))
    return icon


def interface_icon(name, color=None):
    source = QIcon(str(ASSET_DIR / "icons" / f"{name}.svg"))
    if not color:
        return source
    tinted = QIcon()
    for size in (16, 18, 20, 24, 32, 36, 40, 48, 60):
        image = source.pixmap(size, size)
        painter = QPainter(image)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
        painter.fillRect(image.rect(), QColor(color))
        painter.end()
        tinted.addPixmap(image)
    return tinted


def set_action_icon(button, name):
    color = "#183019" if button.objectName() == "primary" else None
    button.setIcon(interface_icon(name, color))
    button.setIconSize(QSize(18, 18))
