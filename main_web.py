"""SecretBook Web UI 入口——pywebview 窗口（本地渲染，零网络服务）。"""
import sys
from pathlib import Path

import webview

sys.path.insert(0, str(Path(__file__).resolve().parent))

from webui.bridge import Bridge   # noqa: E402
from webui.server import serve_static   # noqa: E402


def main():
    bridge = Bridge()
    base_url, _server = serve_static()   # 本地 HTTP：绕过 WebView2 file:// 挂起
    window = webview.create_window(
        'SecretBook 密码本',
        url=base_url + '/index.html',
        js_api=bridge,
        width=1160, height=720,
        min_size=(960, 620),
        background_color='#0e1116',
    )
    bridge.window = window
    # 开发期可加 debug=True；生产关闭（禁右键菜单/开发者工具）
    webview.start(debug=False)


if __name__ == '__main__':
    main()
