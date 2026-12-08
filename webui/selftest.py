"""Web UI 自测驱动——程序化点击/填表 + 逐屏截图（自己看自己迭代）。

用法：python webui/selftest.py
产出：webui/shots/01-login.png … 07-quick.png + 结果报告
"""
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.makedirs(os.path.join(HERE, 'shots'), exist_ok=True)

import pyperclip
import webview

sys.path.insert(0, ROOT)
from webui.server import serve_static

sys.path.insert(0, ROOT)

SHOTS = os.path.join(HERE, 'shots')
results = []


def report(step, ok, detail=''):
    results.append((step, ok, detail))
    print(f"{'✅' if ok else '❌'} {step} {detail}", flush=True)


def shot(win, name):
    try:
        import ctypes

        from webui.winshot import shot_hwnd
        hwnd = int(win.native.Handle)
        buf = ctypes.create_unicode_buffer(64)
        ctypes.windll.user32.GetWindowTextW(hwnd, buf, 64)
        title = buf.value
        # 置顶 + 前台（防遮挡）
        ctypes.windll.user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0001 | 0x0002)
        ctypes.windll.user32.SetForegroundWindow(hwnd)
        time.sleep(0.35)
        img = shot_hwnd(hwnd)
        if img is None:
            raise RuntimeError('PrintWindow 失败')
        img.convert('RGB').save(os.path.join(SHOTS, name))
        # 全屏抓图兜底（我看整个屏幕找窗口）
        from PIL import ImageGrab
        ImageGrab.grab().save(os.path.join(SHOTS, name.replace('.png', '-screen.png')))
        print(f'  [shot] {name} 窗口标题={title!r}', flush=True)
    except Exception as e:
        print(f'  截图失败 {name}: {e}', flush=True)


def main():
    from webui.bridge import Bridge

    # 预置自测账户与样本数据（走真实 DataManager）
    dm = Bridge().dm   # 独立实例仅用于注册/埋数据；bridge 用自己的
    if not dm.register_user('selftest', 'Str0ng!Pass'):
        pass   # 已存在
    dm.login_user('selftest', 'Str0ng!Pass')

    bridge = Bridge()
    base_url, _srv = serve_static()
    window = webview.create_window(
        'SecretBook 自测', base_url + '/index.html',
        js_api=bridge, width=1160, height=720, background_color='#0e1116')
    bridge.window = window
    webview.start(driver, (bridge,), storage_path=tempfile.mkdtemp(prefix='sb-test-'))


def driver(bridge):
    print('[driver] 进入驱动线程', flush=True)
    # 等前端 JS 主动上报就绪（bridge.ui_ready_ack 设事件；比 loaded 事件可靠）
    if not bridge.ui_ready.wait(20):
        report('前端就绪上报', False)
        return
    report('前端就绪上报', True)

    def ev(js):
        return bridge.window.evaluate_js(js)

    def wait(cond_js, timeout=8.0):
        end = time.time() + timeout
        while time.time() < end:
            try:
                if bridge.window.evaluate_js(cond_js):
                    return True
            except Exception as e:   # noqa: BLE001 —— 桥未就绪时轮询属预期
                print(f'  [wait] {e}', flush=True)
            time.sleep(0.3)
        return False

    # 等待 pywebview 桥就绪
    if not wait('!!window.pywebview && !!window.pywebview.api', 15):
        report('桥就绪', False)
        return
    report('桥就绪', True)

    # 登录（真实 DataManager 账户）
    ev("document.getElementById('login-user').value='selftest'")
    ev("document.getElementById('login-pass').value='Str0ng!Pass'")
    ev("document.getElementById('login-btn').click()")
    ok = wait("!document.getElementById('view-main').classList.contains('hidden')", 10)
    report('UI 登录', ok)
    time.sleep(0.5)
    shot(bridge.window, '01-login-success.png')

    # 埋 3 条样本数据（走真实加密通道），再让 UI 重载
    for pwd in (
        {'website': 'GitHub', 'username': 'kyrenbo', 'password': 'Str0ng!Pass1',
         'url': 'https://github.com', 'category': '工作', 'totp_secret': 'JBSWY3DPEHPK3PXP',
         'notes': '', 'strength_score': 92},
        {'website': '微博', 'username': '@ren', 'password': 'weakpw',
         'url': '', 'category': '社交', 'totp_secret': '',
         'notes': '测试弱密码', 'strength_score': 30},
        {'website': '招商银行', 'username': 'ren01', 'password': 'Bank#2026x',
         'url': 'https://cmbchina.com', 'category': '金融', 'totp_secret': '',
         'notes': '', 'strength_score': 85},
    ):
        bridge.dm.save_password(dict(pwd))
    ev('loadEntries()')
    time.sleep(0.6)
    n = ev("document.querySelectorAll('#entry-list .entry-row').length")
    report('列表渲染 3 行', n == 3, f'实际 {n}')
    shot(bridge.window, '02-workbench.png')

    # 选中第一条 → 详情面板
    ev("document.querySelectorAll('#entry-list .entry-row')[0].click()")
    time.sleep(0.8)
    ok = bool(ev("document.querySelector('#detail .d-title')?.textContent"))
    report('详情面板联动', ok)
    shot(bridge.window, '03-detail.png')

    # 复制密码（防护钩子）
    ev("document.querySelector(\"#detail [data-copy='password']\").click()")
    time.sleep(0.5)
    clip = pyperclip.paste()
    report('复制密码到剪贴板', clip == 'Str0ng!Pass1', f'得到 {clip[:4]}***')

    # 健康仪表盘
    ev("document.querySelector(\".rail-btn[data-nav='health']\").click()")
    time.sleep(0.8)
    ok = bool(ev("document.querySelector('#dash .hero')"))
    report('健康仪表盘', ok)
    shot(bridge.window, '04-health.png')

    # 日志页
    ev("document.querySelector(\".rail-btn[data-nav='logs']\").click()")
    time.sleep(0.6)
    ok = bool(ev("document.querySelectorAll('#logs .log-row').length >= 1"))
    report('安全日志页', ok)
    shot(bridge.window, '05-logs.png')

    # 主题切换
    ev("document.getElementById('theme-toggle').click()")
    time.sleep(0.4)
    ev("document.querySelector(\".rail-btn[data-nav='entries']\").click()")
    time.sleep(0.4)
    shot(bridge.window, '06-light.png')
    ev("document.getElementById('theme-toggle').click()")   # 切回深色
    time.sleep(0.4)

    # Ctrl+K 快速搜索 + Enter 复制
    ev("document.dispatchEvent(new KeyboardEvent('keydown',"
       "{key:'k',ctrlKey:true,bubbles:true}))")
    time.sleep(0.4)
    ev("document.getElementById('quick-input').value='git'")
    ev("document.getElementById('quick-input').dispatchEvent(new Event('input'))")
    time.sleep(0.4)
    rows = ev("document.querySelectorAll('#quick-results .q-row').length")
    report('快速搜索过滤', rows == 1, f'实际 {rows} 行')
    pyperclip.copy('')   # 清剪贴板验证 Enter 复制
    ev("document.getElementById('quick-input').dispatchEvent("
       "new KeyboardEvent('keydown',{key:'Enter',bubbles:true}))")
    time.sleep(0.5)
    clip = pyperclip.paste()
    report('快速搜索 Enter 复制', clip == 'Str0ng!Pass1', f'得到 {clip[:4]}***')
    shot(bridge.window, '07-quick.png')

    print('\n=== 自测结果 ===')
    passed = sum(1 for _, ok, _ in results if ok)
    print(f'{passed}/{len(results)} 通过', flush=True)
    if passed < len(results):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
