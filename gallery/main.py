# ==== DEMO ====
from bubble.QUI import *
from bubble.navigate import *
from bubble.uiml import load_layout, register_parser, init_window
from bubble.i18n import i18nManager
from bubble.color_manager import ColorModeManager

from pathlib import Path
import os

def assets(*path):
    path = os.path.join(CWD, 'assets', *path)

    if not os.path.exists(path):
        raise FileNotFoundError(f'Path {path} is not exist.')
    return path

CWD = Path(__file__).parent.resolve()

i18n = i18nManager()
register_parser(i18n)

with open(assets('langs.json'), 'r', encoding='utf-8') as f:
    langs = f.read()
i18n.add_from_json(langs)

def main() -> int:
    app = QApplication(sys.argv)

    manager = ColorModeManager()
    window = init_window(assets('uis/mainWindow.uiml'), manager)

    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
