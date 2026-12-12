"""Web UI 桥——把现有逻辑层暴露给前端（本地 HTTP JSON API）。

安全边界：
- bridge 仅暴露白名单方法（白名单见 server.API_WHITELIST）；HTTP 层统一经 call() 串行执行
- 锁定 / 未登录时数据类 API 一律拒绝——前端遮罩只是视觉层，可被绕过，拒绝必须在服务端
- 复制密码走 pyperclip + 30s 自动清空防护；可复制字段有白名单（否则 'totp_secret' 这类
  键可绕过自动清空）
- TOTP 实时码按需计算，不批量明文返回
- 安全日志按账户隔离，且需登录才可读
"""
from __future__ import annotations

import threading
import time
from typing import ClassVar

from utils import security_log as events
from utils.clipboard_guard import ClipboardGuard
from utils.data_manager import DataManager
from utils.health_report import scan_password_health
from utils.password_tools import evaluate_strength
from utils.password_tools import generate_password as make_password
from utils.security_log import SecurityLog
from utils.totp import generate_totp

try:   # headless/无剪贴板环境优雅降级：仅复制功能不可用，其余 API 正常
    import pyperclip
except ImportError:   # pragma: no cover
    pyperclip = None


class Bridge:
    """前端可调用的全部方法（返回 JSON 可序列化结构）"""

    MAX_UNLOCK_ATTEMPTS = 5   # 锁屏连续失败上限，达限升级强制注销（对齐桌面版）
    CONFIRM_WORD = 'EXPORT'   # 与桌面版 csv_warning_dialog 一致（区分大小写）
    # copy_field 可复制字段白名单（值为面向用户的字段名）。
    # 此前 field 是任意键：传 'totp_secret' 就能把两步验证种子复制走，且不走自动清空。
    # totp_code 复制的是现算的 6 位验证码（30 秒内有效），不是条目里的种子
    COPYABLE_FIELDS: ClassVar[dict[str, str]] = {
        'username': '用户名', 'password': '密码', 'url': '网址', 'notes': '备注',
        'totp_code': '验证码',
    }

    def __init__(self, data_dir: str | None = None):
        # data_dir=None → 真实密码库目录（~/.secretbook）。自测 / E2E 必须显式传隔离目录——
        # 旧自测脚本没传，把已知密码的账户注册进了用户真实密码库
        self.dm = DataManager(data_dir)
        self.seclog = SecurityLog()
        self.guard = ClipboardGuard()
        self._copied_secret: str | None = None
        self._clear_timer: threading.Timer | None = None
        self._logged_in_user: str | None = None
        self._locked = False              # 锁屏状态（真锁定：凭主密码解锁）
        self._unlock_failures = 0
        self._last_export: dict | None = None   # 最近一次明文导出（内存态，重启清零）
        # DataManager 的 current_user / encryption_key 是实例级共享态：API 串行执行，
        # 杜绝并发请求在换账户 / 解锁重派生密钥的瞬间读写交错
        self._mu = threading.RLock()
        self._notify: list[str] = []      # 待推送给前端的一次性提示（心跳响应捎带）

    # ---------- 调度 / 提示 ----------

    def call(self, name: str, **payload):
        """HTTP 层统一入口：串行执行白名单方法（测试与自测直接调方法，不经此）"""
        with self._mu:
            return getattr(self, name)(**payload)

    def _notify_push(self, message: str) -> None:
        with self._mu:
            self._notify.append(message)

    def drain_notifications(self) -> list[str]:
        """取出并清空待推送提示（心跳响应捎带；每条只送达一次）"""
        with self._mu:
            out, self._notify = self._notify, []
            return out

    def _log(self, event: str, detail: str = '', user: str | None = None) -> None:
        """记安全日志并打账户标（登录失败的标 = 被尝试的用户名）"""
        self.seclog.record(event, detail,
                           user=self._logged_in_user if user is None else user)

    # ---------- 账户 ----------

    def login(self, username: str, password: str):
        if not isinstance(username, str) or not isinstance(password, str):
            return {'ok': False, 'message': '用户名或主密码错误'}
        name = username.strip()
        if self.dm.login_user(name, password):
            self._logged_in_user = name
            self._log(events.EVENT_LOGIN_SUCCESS, f'登录 {name}')
            return {'ok': True, 'username': name}
        self._log(events.EVENT_LOGIN_FAILURE, f'登录失败 {name}', user=name)
        return {'ok': False, 'message': '用户名或主密码错误'}

    def logout(self):
        if self._logged_in_user:
            self._log(events.EVENT_LOGOUT, f'用户注销：{self._logged_in_user}')
        self._logged_in_user = None
        self.dm.current_user = None          # 解密密钥一并丢弃
        self.dm.encryption_key = None
        self._locked = False
        self._unlock_failures = 0
        self._copied_secret = None
        return {'ok': True}

    # ---------- 锁屏遮罩（真锁定：只能凭主密码解锁；Esc 不退出） ----------

    def lock(self, reason: str = 'manual'):
        """软锁定：保持会话、遮罩全部内容；连续失败达上限升级强制注销。

        reason='idle' 是前端空闲超时触发的自动锁定——日志里与手动锁屏是两件事。
        """
        self._require_login()
        self._locked = True
        self._unlock_failures = 0
        if reason == 'idle':
            self._log(events.EVENT_LOCK, '空闲超时自动锁定')
        else:
            self._log(events.EVENT_MANUAL_LOCK, '手动锁屏（遮罩）')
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
            self._log(events.EVENT_MANUAL_LOCK, '遮罩解锁成功')
            return {'ok': True}
        self._unlock_failures += 1
        remaining = self.MAX_UNLOCK_ATTEMPTS - self._unlock_failures
        if remaining <= 0:
            self._log(events.EVENT_MANUAL_LOCK, '锁屏连续解锁失败达上限，强制注销')
            self._logged_in_user = None
            self._locked = False
            self._unlock_failures = 0
            return {'ok': False, 'locked_out': True,
                    'message': '连续失败达上限，已强制注销——请重新登录'}
        self._log(events.EVENT_MANUAL_LOCK, f'遮罩解锁失败（剩 {remaining} 次）')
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
        """复制白名单字段；密码走 30s 自动清空防护"""
        self._require_login()
        if field not in self.COPYABLE_FIELDS:
            return {'ok': False, 'message': '不支持复制该字段'}
        if pyperclip is None:
            return {'ok': False, 'message': '当前环境无剪贴板（headless），复制不可用'}
        for pwd in self.dm.get_user_passwords():
            if pwd.get('id') == entry_id:
                if field == 'totp_code':
                    secret = pwd.get('totp_secret', '')
                    if not secret:
                        return {'ok': False, 'message': '该条目未绑定两步验证'}
                    pyperclip.copy(generate_totp(secret))
                    return {'ok': True, 'message': '验证码已复制'}
                if field == 'password':
                    secret = pwd.get('password', '')
                    pyperclip.copy(secret)
                    self._arm_auto_clear(secret)
                    return {'ok': True, 'message': '密码已复制（30 秒后自动清除）'}
                value = pwd.get(field, '')
                if value:
                    pyperclip.copy(value)
                    return {'ok': True, 'message': f'{self.COPYABLE_FIELDS[field]}已复制'}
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

    # ---------- 密码工具 ----------
    # 与桌面版共用 utils.password_tools。前端此前自带一套生成器和强度公式，各算各的：
    # 像 abc12345 这样的顺序密码，前端公式算出「中 66」，后端判为「极弱 0」——
    # 填表时看到的强度和存进去之后列表里的分数对不上

    def generate_password(self, length=16, use_upper=True, use_lower=True,
                          use_digits=True, use_symbols=True, exclude_ambiguous=True):
        """生成密码学安全的随机密码（随机源是 secrets）"""
        self._require_login()
        try:
            password = make_password(
                length=int(length or 0), use_upper=bool(use_upper),
                use_lower=bool(use_lower), use_digits=bool(use_digits),
                use_symbols=bool(use_symbols), exclude_ambiguous=bool(exclude_ambiguous))
        except (TypeError, ValueError):
            return {'ok': False,
                    'message': '生成参数不合法：长度需在 8-128 之间，且至少启用一类字符'}
        return {'ok': True, 'password': password}

    def evaluate_strength(self, password=''):
        """强度评估：等级 / 熵 / 改进建议。score 与列表里的强度分数同源（等级 × 25）"""
        self._require_login()
        if not isinstance(password, str):
            return {'ok': False, 'message': '参数不合法'}
        result = evaluate_strength(password)   # 模块级函数（utils.password_tools）
        return {'ok': True, 'score': result['score'] * 25, 'level': result['score'],
                'label': result['label'], 'entropy': result['entropy'],
                'suggestions': list(result['suggestions'])}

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
            self._log(events.EVENT_DELETE_ENTRY, f'删除条目 id={entry_id}')
        return {'ok': ok, 'message': '已删除' if ok else '条目不存在'}

    # ---------- 健康扫描 ----------

    def health_scan(self):
        self._require_login()
        passwords = self.dm.get_user_passwords()      # 解密一次复用（此前同一请求解密四遍）
        r = scan_password_health(passwords)
        from utils.health_report import get_password_age_report
        stale = [{'id': entry.get('id'), 'website': entry.get('website', ''),
                  'username': entry.get('username', '')}
                 for entry, _r in get_password_age_report(passwords)]
        weak = [{'id': e.get('id'), 'website': e.get('website', ''),
                 'score': res['score'] * 25} for e, res in r['weak']]
        return {
            'total': r['total'], 'health_score': r['health_score'],
            'weak_count': len(weak), 'weak': weak, 'stale': stale,
            'reused_count': len(r['reused']),
            'totp_count': sum(1 for e in passwords if e.get('totp_secret')),
        }

    # ---------- CSV 明文导出（高风险：三段式确认的服务端终态） ----------

    def export_csv(self, confirm_word: str):
        """明文 CSV 导出：确认词校验 + build_csv（含公式注入防护）+ seclog 记录。

        三段式的前两段（风险告知/勾选确认）在前端对话框完成；本方法只认
        确认词——与服务端校验同构，绕过前端直接调 API 也过不了这关。
        """
        self._require_login()
        if confirm_word != self.CONFIRM_WORD:
            # 是「导出被拒」不是「登录失败」——此前错记成 login_fail，污染失败登录统计
            self._log(events.EVENT_EXPORT_DENIED, '确认词错误，明文导出被拒绝')
            return {'ok': False,
                    'message': f'确认词不匹配（区分大小写，需输入 {self.CONFIRM_WORD}）'}
        passwords = self.dm.get_user_passwords()
        if not passwords:
            return {'ok': False, 'message': '密码库为空，无可导出内容'}
        from utils.csv_export import build_csv
        csv_text = build_csv(passwords)
        self._log(events.EVENT_CSV_PLAINTEXT, f'导出 {len(passwords)} 条明文 CSV')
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
        self._log(events.EVENT_STATS_VIEWED, '查看密码库统计')
        from utils.vault_stats import get_vault_stats
        return get_vault_stats(self.dm.get_user_passwords())

    # ---------- 安全日志 ----------

    def seclog_tail(self, n: int = 50):
        """当前账户的安全事件（需登录；同一进程换账户后互不可见）"""
        self._require_login()
        items = self.seclog.entries_for(self._logged_in_user or '')
        return {'items': [
            {'time': e.ts.strftime('%m-%d %H:%M:%S'), 'event': e.event,
             'label': events.EVENT_LABELS.get(e.event, e.event), 'detail': e.detail}
            for e in items[:n]
        ]}

    # ---------- 自测种子（仅 --selftest 模式经 /api/demo_seed 调用） ----------

    DEMO_USER = ('selftest', 'Str0ng!Pass')   # 公开的演示凭据——只存在于隔离数据目录

    def seed_demo(self):
        """视觉验收用：注册演示账户 + 样本数据并登录。调用方必须保证数据目录已隔离。"""
        user, password = self.DEMO_USER
        self.dm.register_user(user, password)      # 已存在时返回 False，无妨
        if not self.dm.login_user(user, password):
            return {'ok': False}
        self._logged_in_user = user
        for pwd in (
            {'website': 'GitHub', 'username': 'kyrenbo', 'password': 'Str0ng!Pass1',
             'url': 'https://github.com', 'category': '工作',
             'totp_secret': 'JBSWY3DPEHPK3PXP', 'notes': '', 'strength_score': 92},
            {'website': '微博', 'username': '@ren', 'password': 'weakpw',
             'url': '', 'category': '社交', 'totp_secret': '',
             'notes': '测试弱密码', 'strength_score': 30},
            {'website': '招商银行', 'username': 'ren01', 'password': 'Bank#2026x',
             'url': 'https://cmbchina.com', 'category': '金融', 'totp_secret': '',
             'notes': '', 'strength_score': 85},
        ):
            self.dm.save_password(dict(pwd))
        return {'ok': True}

    # ---------- 剪贴板防护 ----------

    def _arm_auto_clear(self, secret: str):
        self._copied_secret = secret
        if self._clear_timer:
            self._clear_timer.cancel()
        self._clear_timer = threading.Timer(30.0, self._auto_clear)
        self._clear_timer.daemon = True
        self._clear_timer.start()

    def _auto_clear(self):
        try:
            current = pyperclip.paste()
            if self._copied_secret and current == self._copied_secret:
                pyperclip.copy('')
                # 经心跳响应捎带给前端（pywebview 时代的 window.evaluate_js 已随架构废弃）
                self._notify_push('剪贴板中的密码已自动清除')
        except Exception:  # noqa: S110 -- 剪贴板被其他进程占用等：本次不清，不能炸后台计时线程
            pass
        finally:
            self._copied_secret = None
