"""QML 原型离屏渲染 → PNG（processEvents 驱动，无 exec 挂起风险）"""
import os
import sys

os.environ['QT_LOGGING_RULES'] = 'qt.quick*=false'

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine

app = QGuiApplication(sys.argv)


def render(dark: bool, out_png: str):
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty('assetDir', HERE)   # 先于 setSource
    engine.load(QUrl.fromLocalFile(os.path.join(HERE, 'main.qml')))
    if not engine.rootObjects():
        for e in engine.errors():
            print(e.toString())
        raise SystemExit('QML 加载失败')
    win = engine.rootObjects()[0]
    win.setProperty('dark', dark)
    win.show()

    # 真窗口展示（用户可见），用系统截屏抓图
    for _ in range(120):
        app.processEvents()
    screen = win.screen() or app.primaryScreen()
    shot = screen.grabWindow(int(win.winId()))
    shot.save(out_png)
    print('saved', out_png, shot.width(), 'x', shot.height())
    win.close()
    engine.deleteLater()


render(True, os.path.join(HERE, 'sds_qml_dark.png'))
render(False, os.path.join(HERE, 'sds_qml_light.png'))
print('done')
