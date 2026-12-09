"""Web UI 桥——把现有逻辑层暴露给前端（pywebview js_api）。

安全边界：
- 窗口本地渲染，无任何网络服务；bridge 仅暴露白名单方法
- 复制密码统一走 copy_password（pyperclip + 30s 自动清空防护）
- TOTP 实时码按需计算，不批量明文返回
"""
from __future__ import annotations

import threading
import time

from utils.clipboard_guard import ClipboardGuard
from utils.data_manager import DataManager
from utils.health_report import scan_password_health
from utils.password_tools import evaluate_strength
from utils.security_log import SecurityLog
from utils.totp import generate_totp

try:   # headless/无剪贴板环境优雅降级：仅复制功能不可用，其余 API 正常
    import pyperclip
except ImportError:   # pragma: no cover
    pyperclip = None


class Bridge:
    """前端可调用的全部方法（返回 JSON 可序列化结构）"""

    def __init__(self):
        self.dm = DataManager()
        self.seclog = SecurityLog()
        self.guard = ClipboardGuard()
        self._copied_secret: str | None = None
        self._clear_timer: threading.Timer | None = None
        self.window = None   # main_web 注入（evaluate_js 用）
        self._logged_in_user: str | None = None
        self.ui_ready = threading.Event()   # 前端 JS 初始化完成时设置

    def ui_ready_ack(self):
        """前端 app.js 初始化完成后调用（pywebviewready 兜底）"""
        self.ui_ready.set()
        return {'ok': True}

    # ---------- 账户 ----------

    def login(self, username: str, password: str):
        ok = self.dm.login_user(username.strip(), password)
        if ok:
            self._logged_in_user = username.strip()
            self.seclog.record('login', f'登录 {self._logged_in_user}')
            return {'ok': True, 'username': self._logged_in_user}
        self.seclog.record('login_fail', f'登录失败 {username.strip()}')
        return {'ok': False, 'message': '用户名或主密码错误'}

    def logout(self):
        if self._logged_in_user:
            self.seclog.record('logout', '退出登录')
        self._logged_in_user = None
        return {'ok': True}

    # ---------- 密码条目 ----------

    def _require_login(self):
        if not self._logged_in_user:
            raise PermissionError('未登录')

    def list_passwords(self):
        self._require_login()
        out = []
        for pwd in self.dm.get_user_passwords():
            st = evaluate_strength(pwd.get('password', ''))
            out.append({
                'id': pwd.get('id'),
                'website': pwd.get('website', ''),
                'username': pwd.get('username', ''),
                'category': pwd.get('category', ''),
                'url': pwd.get('url', ''),
                'notes': pwd.get('notes', ''),
                'has_totp': bool(pwd.get('totp_secret')),
                'strength': st['score'] * 25,
                'strength_label': st['label'],
            })
        return {'items': out, 'total': len(out)}

    def get_entry(self, entry_id: int):
        self._require_login()
        for pwd in self.dm.get_user_passwords():
            if pwd.get('id') == entry_id:
                return {
                    'id': pwd.get('id'), 'website': pwd.get('website', ''),
                    'username': pwd.get('username', ''), 'password': pwd.get('password', ''),
                    'url': pwd.get('url', ''), 'notes': pwd.get('notes', ''),
                    'category': pwd.get('category', ''),
                    'has_totp': bool(pwd.get('totp_secret')),
                    'strength': evaluate_strength(pwd.get('password', ''))['score'] * 25,
                }
        return {'error': '条目不存在'}

    def copy_field(self, entry_id: int, field: str):
        """复制用户名/密码；密码走 30s 自动清空防护"""
        self._require_login()
        if pyperclip is None:
            return {'ok': False, 'message': '当前环境无剪贴板（headless），复制不可用'}
        for pwd in self.dm.get_user_passwords():
            if pwd.get('id') == entry_id:
                if field == 'password':
                    secret = pwd.get('password', '')
                    pyperclip.copy(secret)
                    self._arm_auto_clear(secret)
                    return {'ok': True, 'message': '密码已复制（30 秒后自动清除）'}
                value = pwd.get(field, '')
                if value:
                    pyperclip.copy(value)
                    return {'ok': True, 'message': f'{field} 已复制'}
                return {'ok': False, 'message': '内容为空'}
        return {'ok': False, 'message': '条目不存在'}

    def totp_code(self, entry_id: int):
        """当前 TOTP 6 位码 + 剩余秒数（前端每秒轮询）"""
        self._require_login()
        for pwd in self.dm.get_user_passwords():
            if pwd.get('id') == entry_id and pwd.get('totp_secret'):
                code = generate_totp(pwd['totp_secret'])
                remaining = 30 - int(time.time()) % 30
                return {'code': code, 'remaining': remaining}
        return {}

    # ---------- 写入操作 ----------

    def add_entry(self, website: str, username: str, password: str,
                  url: str = '', category: str = '', notes: str = '',
                  totp_secret: str = ''):
        """新增条目（查重走 save_password 内建逻辑）"""
        self._require_login()
        ok, message, dup = self.dm.save_password({
            'website': website.strip(), 'username': username.strip(),
            'password': password, 'url': url.strip(),
            'category': category.strip(), 'notes': notes.strip(),
            'totp_secret': totp_secret.strip(),
        })
        return {'ok': ok, 'message': message, 'duplicate': bool(dup)}

    def update_entry(self, entry_id: int, website: str, username: str,
                     password: str, url: str = '', category: str = '',
                     notes: str = '', totp_secret: str = ''):
        """更新条目（保留原 created_at；强度随新密码重算）"""
        self._require_login()
        result = self.dm.update_password(entry_id, {
            'website': website.strip(), 'username': username.strip(),
            'password': password, 'url': url.strip(),
            'category': category.strip(), 'notes': notes.strip(),
            'totp_secret': totp_secret.strip(),
        }, force_update=True)
        ok, message = result[0], result[1]   # (ok, msg, dup) 三元组
        return {'ok': ok, 'message': message}

    def delete_entry(self, entry_id: int):
        """删除条目（前端二次确认后调用）"""
        self._require_login()
        ok = self.dm.delete_password(entry_id)
        if ok:
            self.seclog.record('delete_entry', f'删除条目 id={entry_id}')
        return {'ok': ok, 'message': '已删除' if ok else '条目不存在'}

    # ---------- 健康扫描 ----------

    def health_scan(self):
        self._require_login()
        r = scan_password_health(self.dm.get_user_passwords())
        stale = []
        from utils.health_report import get_password_age_report
        for entry, _r in get_password_age_report(self.dm.get_user_passwords()):
            stale.append({'id': entry.get('id'), 'website': entry.get('website', ''),
                          'username': entry.get('username', '')})
        weak = [{'id': e.get('id'), 'website': e.get('website', ''),
                 'score': res['score'] * 25} for e, res in r['weak']]
        return {
            'total': r['total'], 'health_score': r['health_score'],
            'weak_count': len(weak), 'weak': weak, 'stale': stale,
            'reused_count': len(r['reused']),
            'totp_count': sum(1 for e in self.dm.get_user_passwords()
                              if e.get('totp_secret')),
        }

    # ---------- 库内统计 ----------

    def vault_stats(self):
        """统计卡片：与桌面版 Ctrl+G 同口径（utils/vault_stats）"""
        self._require_login()
        from utils.vault_stats import get_vault_stats
        return get_vault_stats(self.dm.get_user_passwords())

    # ---------- 剪贴板防护 ----------

    def _arm_auto_clear(self, secret: str):
        self._copied_secret = secret
        if self._clear_timer:
            self._clear_timer.cancel()
        self._clear_timer = threading.Timer(30.0, self._auto_clear)
        self._clear_timer.daemon = True
        self._clear_timer.start()

    def _auto_clear(self):
        current = pyperclip.paste()
        if self._copied_secret and current == self._copied_secret:
            pyperclip.copy('')
            if self.window:
                self.window.evaluate_js("window.notify('剪贴板中的密码已自动清除')")
        self._copied_secret = None

    # ---------- 安全日志 ----------

    def seclog_tail(self, n: int = 50):
        # LogEntry 是 dataclass（含 datetime）——pywebview JSON 序列化前手工转
        return {'items': [
            {'time': e.ts.strftime('%m-%d %H:%M:%S'), 'event': e.event, 'detail': e.detail}
            for e in self.seclog.entries()[-n:]
        ]}
