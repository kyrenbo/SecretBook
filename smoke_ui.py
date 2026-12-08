"""UI 全链路离屏冒烟——真实构造 MainWindow，抓启动期错误（不进 CI，手动跑）"""
import os
import sys
import tempfile

os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtWidgets import QApplication

app = QApplication(sys.argv)

from utils.data_manager import DataManager

tmp = tempfile.mkdtemp()
dm = DataManager(data_dir=tmp)
assert dm.register_user('smoke', 'Str0ng!Pass'), '注册失败'
assert dm.login_user('smoke', 'Str0ng!Pass'), '登录失败'

from ui.main_window import MainWindow

w = MainWindow(dm)
w.resize(1080, 680)
print('① 主窗口构造 OK')

# 条目流：新增→列表→详情面板
assert w.password_handler.add_password.__doc__ is not None
w.passwords = [
    {'id': 1, 'website': 'GitHub', 'username': 'kyrenbo', 'password': 'Str0ng!Pass1',
     'strength_score': 92, 'updated_at': '2026-12-01', 'totp_secret': '', 'notes': ''},
    {'id': 2, 'website': '微博', 'username': '@ren', 'password': 'weak',
     'strength_score': 34, 'updated_at': '2025-01-01', 'totp_secret': 'JBSWY3DP', 'notes': ''},
]
w.entry_list.update_data(w.passwords)
assert w.entry_list.count() == 2, w.entry_list.count()
print('② 列表渲染 OK（2 行）')

w.entry_list.setCurrentRow(0)
assert w.detail_panel._entry is not None, '详情面板未收到选中'
print('③ 详情面板联动 OK')

# 主题即时切换（三栏重渲染路径）
w.on_theme_changed('dark')
print('④ 深色切换 OK')
w.on_theme_changed('light')
print('⑤ 浅色切回 OK')

# 健康仪表盘页
w.health_dashboard.rebuild(w.passwords)
assert w.health_dashboard._root.count() >= 3
print('⑥ 仪表盘重绘 OK')

# Ctrl+K 快速搜索
w.quick_search.open_with(w.passwords)
assert w.quick_search.results.count() >= 1
w.quick_search._copy_current()
print('⑦ 快速搜索+复制 OK')

# 锁屏遮罩
w.engage_lock_overlay()
assert w.lock_state.engaged is True
print('⑧ 锁屏遮罩 OK')

print('=== UI 冒烟全部通过 ===')
