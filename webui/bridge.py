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

    MAX_UNLOCK_ATTEMPTS = 5   # 锁屏连续失败上限，达限升级强制注销（对齐桌面版）

    def __init__(self):
        self.dm = DataManager()
        self.seclog = SecurityLog()
        self.guard = ClipboardGuard()
        self._copied_secret: str | None = None
        self._clear_timer: threading.Timer | None = None
        self.window = None   # main_web 注入（evaluate_js 用）
        self._logged_in_user: str | None = None
        self._locked = False              # 锁屏状态（真锁定：凭主密码解锁）
        self._unlock_failures = 0
        self._last_export: dict | None = None   # 最近一次明文导出（内存态，重启清零）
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
        self._locked = False
        self._unlock_failures = 0
        return {'ok': True}

    # ---------- 锁屏遮罩（真锁定：只能凭主密码解锁；Esc 不退出） ----------

    def lock(self):
        """软锁定：保持会话、遮罩全部内容；连续失败达上限升级强制注销"""
        self._require_login()
        self._locked = True
        self._unlock_failures = 0
        self.seclog.record('lock', '锁屏（手动）')
        return {'ok': True, 'locked': True, 'user': self._logged_in_user}

    def lock_status(self):
        return {'locked': self._locked, 'user': self._logged_in_user,
                'remaining': max(0, self.MAX_UNLOCK_ATTEMPTS - self._unlock_failures)}

    def unlock_attempt(self, password: str):
        """主密码解锁：成功清零计数；失败计数累加，达上限强制注销防暴力试解"""
        if not self._locked:
            return {'ok': True, 'message': '未处于锁定状态'}
        ok = self.dm.login_user(self._logged_in_user or '', password)
        if ok:
            self._locked = False
            self._unlock_failures = 0
            self.seclog.record('unlock', '锁屏解锁成功')
            return {'ok': True}
        self._unlock_failures += 1
        remaining = self.MAX_UNLOCK_ATTEMPTS - self._unlock_failures
        if remaining <= 0:
            self.seclog.record('logout', '锁屏连续解锁失败达上限，强制注销')
            self._logged_in_user = None
            self._locked = False
            self._unlock_failures = 0
            return {'ok': False, 'locked_out': True,
                    'message': '连续失败达上限，已强制注销——请重新登录'}
        self.seclog.record('lock_fail', f'锁屏解锁失败（剩 {remaining} 次）')
        return {'ok': False, 'remaining': remaining,
                'message': f'主密码错误，剩余尝试次数：{remaining}'}

    # ---------- 密码条目 ----------

    def _require_login(self):
        if self._locked:
            # 安全层：锁定时数据类 API 一律拒绝（前端遮罩只是视觉层，可被绕过）
            raise PermissionError('已锁定——请先输入主密码解锁')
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

    # ---------- CSV 明文导出（高风险：三段式确认的服务端终态） ----------

    CONFIRM_WORD = 'EXPORT'   # 与桌面版 csv_warning_dialog 一致（区分大小写）

    def export_csv(self, confirm_word: str):
        """明文 CSV 导出：确认词校验 + build_csv（含公式注入防护）+ seclog 记录。

        三段式的前两段（风险告知/勾选确认）在前端对话框完成；本方法只认
        确认词——与服务端校验同构，绕过前端直接 fetch 也过不了这关。
        """
        self._require_login()
        if confirm_word != self.CONFIRM_WORD:
            self.seclog.record('login_fail', 'CSV 导出确认词错误')
            return {'ok': False,
                    'message': f'确认词不匹配（区分大小写，需输入 {self.CONFIRM_WORD}）'}
        passwords = self.dm.get_user_passwords()
        if not passwords:
            return {'ok': False, 'message': '密码库为空，无可导出内容'}
        from utils.csv_export import build_csv
        csv_text = build_csv(passwords)
        self.seclog.record('csv_plaintext_export',
                           f'导出 {len(passwords)} 条明文 CSV')
        self._last_export = {'count': len(passwords),
                             'at': time.strftime('%Y-%m-%d %H:%M:%S')}
        return {'ok': True, 'csv': csv_text,
                'filename': f"secretbook-export-{time.strftime('%Y%m%d-%H%M%S')}.csv",
                'count': len(passwords)}

    def export_state(self):
        """最近一次明文导出的内存态（供前端持久警示条；进程重启即清零）"""
        self._require_login()
        return {'recent': self._last_export}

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
