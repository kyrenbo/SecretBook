"""数据管理模块。

v1.1.0 变更:
- 用户记录升级为 version 2：PBKDF2 口令哈希 + 密码派生的加密密钥
- v1.0 旧用户在登录时自动透明迁移（无需手动操作，密钥材料升级后旧密钥立即失效）
- 密码记录 ID 改为按最大 ID 递增分配（v1.0 在删除记录后新增会复用旧 ID，
  可能导致编辑/删除命中错误记录）
- users.json 改为原子写入，避免写入过程中断导致整个密码库损坏
"""

import base64
import hashlib
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Optional

from .crypto import CryptoManager

# 当前用户记录格式版本
FORMAT_VERSION = 2
# 密码历史版本保留上限
HISTORY_LIMIT = 3


class DataManager:
    """数据管理器"""

    def __init__(self, data_dir: Optional[str] = None):
        self.data_dir = Path(data_dir) if data_dir else Path.home() / '.secretbook'
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.users_file = self.data_dir / 'users.json'
        self.current_user = None
        self.encryption_key = None

    # ---------- 存储层 ----------

    def load_users(self) -> dict:
        """加载用户数据"""
        if self.users_file.exists():
            try:
                with open(self.users_file, encoding='utf-8') as f:
                    return json.load(f)
            except json.JSONDecodeError as e:
                # 显式报错优于静默重置（静默重置会让用户误以为密码全部丢失）
                raise ValueError(
                    f"用户数据文件已损坏，无法读取：{self.users_file}。"
                    f"请从备份恢复该文件后再启动。原始错误：{e}"
                ) from e
        return {}

    def save_users(self, users_data: dict):
        """原子保存用户数据（先写临时文件再替换，防止写入中断损坏密码库）"""
        tmp_file = self.users_file.with_suffix('.json.tmp')
        with open(tmp_file, 'w', encoding='utf-8') as f:
            json.dump(users_data, f, ensure_ascii=False, indent=2)
        os.replace(tmp_file, self.users_file)

    # ---------- 账户 ----------

    def _new_user_record(self, username: str, password: str) -> dict:
        """构建 version 2 用户记录

        - login_salt / password_hash：登录口令校验（PBKDF2 + 随机盐）
        - kdf_salt：数据加密密钥派生（与登录哈希使用不同盐，互不泄露）
        """
        login_salt = CryptoManager.generate_salt()
        kdf_salt = CryptoManager.generate_salt()
        return {
            'version': FORMAT_VERSION,
            'login_salt': base64.b64encode(login_salt).decode(),
            'password_hash': CryptoManager.hash_password(password, login_salt),
            'kdf_salt': base64.b64encode(kdf_salt).decode(),
            'iterations': CryptoManager.ITERATIONS,
            'created_at': datetime.now().isoformat(),
            'next_id': 1,
            'passwords': []
        }

    def register_user(self, username: str, password: str) -> bool:
        """注册用户"""
        users = self.load_users()
        if username in users:
            return False

        users[username] = self._new_user_record(username, password)
        self.save_users(users)
        return True

    def login_user(self, username: str, password: str) -> bool:
        """用户登录。v1.0 旧格式用户在首次登录时自动迁移到 version 2。"""
        users = self.load_users()
        if username not in users:
            return False

        user = users[username]
        version = user.get('version', 1)

        if version >= FORMAT_VERSION:
            iterations = user.get('iterations', CryptoManager.ITERATIONS)
            login_salt = base64.b64decode(user['login_salt'])
            if not CryptoManager.verify_password(
                    password, login_salt, user['password_hash'], iterations):
                return False
            kdf_salt = base64.b64decode(user['kdf_salt'])
            self.encryption_key = CryptoManager.derive_key(
                password, kdf_salt, iterations)
        else:
            # v1.0 旧格式：裸 SHA256 校验，通过后整体升级
            password_hash = hashlib.sha256(password.encode()).hexdigest()
            if user['password_hash'] != password_hash:
                return False
            self._migrate_user_v1_to_v2(users, username, password)

        self.current_user = username
        return True

    def _migrate_user_v1_to_v2(self, users: dict, username: str, password: str):
        """将 v1.0 用户记录透明升级到 version 2。

        v1.0 缺陷：加密密钥由用户名派生（固定盐），知道用户名即可解密全部数据；
        登录口令为无盐 SHA256。迁移后旧密钥材料立即失效。
        """
        user = users[username]
        legacy_key = CryptoManager.generate_legacy_key(username)

        record = self._new_user_record(username, password)
        # 保留原始注册时间
        if user.get('created_at'):
            record['created_at'] = user['created_at']

        kdf_salt = base64.b64decode(record['kdf_salt'])
        new_key = CryptoManager.derive_key(password, kdf_salt)

        migrated, failed = 0, 0
        for item in user.get('passwords', []):
            try:
                plain = CryptoManager.decrypt_data(item['data'], legacy_key)
                new_item = {
                    'id': item['id'],
                    'data': CryptoManager.encrypt_data(plain, new_key),
                    'created_at': item.get('created_at'),
                }
                if item.get('updated_at'):
                    new_item['updated_at'] = item['updated_at']
                record['passwords'].append(new_item)
                migrated += 1
            except Exception:
                # 单条损坏时不阻塞整体迁移，保留原样避免数据丢失
                record['passwords'].append(item)
                failed += 1

        # ID 计数器从已有最大 ID 之后继续
        record['next_id'] = max(
            (item['id'] for item in record['passwords']), default=0) + 1
        users[username] = record
        self.save_users(users)
        self.encryption_key = new_key

        if failed:
            print(f"警告：{failed} 条密码记录迁移失败（数据可能已损坏），已保留原样")

    # ---------- 密码记录 ----------

    def _next_password_id(self, users: dict) -> int:
        """分配密码记录 ID：使用单调递增计数器，删除记录后绝不复用旧 ID。

        对缺少计数器的记录（异常情况）回退为当前最大 ID + 1。
        """
        user = users[self.current_user]
        passwords = user.get('passwords', [])
        next_id = user.get('next_id')
        if not next_id:
            next_id = max((item['id'] for item in passwords), default=0) + 1
        user['next_id'] = next_id + 1
        return next_id

    def get_user_passwords(self) -> list:
        """获取当前用户的密码列表"""
        if not self.current_user:
            return []

        users = self.load_users()
        encrypted_passwords = users[self.current_user].get('passwords', [])

        passwords = []
        for encrypted_item in encrypted_passwords:
            try:
                decrypted_data = CryptoManager.decrypt_data(
                    encrypted_item['data'], self.encryption_key
                )
                password_data = json.loads(decrypted_data)
                password_data['id'] = encrypted_item['id']
                passwords.append(password_data)
            except Exception:  # noqa: S112 -- 静默跳过无法解密的损坏数据属刻意设计
                continue

        return passwords

    def check_password_exists(self, website: str, username: str,
                              exclude_id: Optional[int] = None) -> dict:
        """检查密码是否已存在

        Args:
            website: 网站/应用名
            username: 用户名
            exclude_id: 排除的密码ID（用于编辑时检查）

        Returns:
            {'exists': bool, 'password': dict or None}
        """
        if not self.current_user:
            return {'exists': False, 'password': None}

        passwords = self.get_user_passwords()

        for password in passwords:
            if (password.get('website', '').lower() == website.lower() and
                password.get('username', '').lower() == username.lower() and
                (exclude_id is None or password.get('id') != exclude_id)):
                return {'exists': True, 'password': password}

        return {'exists': False, 'password': None}

    def save_password(self, password_data: dict, force_save: bool = False) -> tuple:
        """保存密码

        Args:
            password_data: 密码数据
            force_save: 强制保存（忽略重复检查）

        Returns:
            (成功状态, 消息, 重复的密码数据或None)
        """
        if not self.current_user:
            return False, "用户未登录", None

        # 检查唯一性（除非强制保存）
        if not force_save:
            check_result = self.check_password_exists(
                password_data.get('website', ''),
                password_data.get('username', '')
            )

            if check_result['exists']:
                return False, "密码已存在", check_result['password']

        users = self.load_users()

        # 加密密码数据
        data_to_encrypt = json.dumps(password_data, ensure_ascii=False)
        encrypted_data = CryptoManager.encrypt_data(data_to_encrypt, self.encryption_key)

        encrypted_item = {
            'id': self._next_password_id(users),
            'data': encrypted_data,
            'created_at': datetime.now().isoformat()
        }

        users[self.current_user]['passwords'].append(encrypted_item)
        self.save_users(users)
        return True, "保存成功", None

    def _decrypt_item(self, item: dict) -> Optional[dict]:
        """解密单条记录；失败返回 None（不抛异常）"""
        try:
            plain = CryptoManager.decrypt_data(item['data'], self.encryption_key)
            return json.loads(plain)
        except Exception:
            return None

    def get_password_history(self, password_id: int) -> list:
        """获取某条密码的历史版本（旧→新排序，不含当前版）"""
        if not self.current_user:
            return []
        users = self.load_users()
        for item in users[self.current_user]['passwords']:
            if item['id'] == password_id:
                out = []
                for h in item.get('history', []):
                    plain = self._decrypt_item(h)
                    if plain is not None:
                        out.append(plain)
                return out
        return []

    def revert_password(self, password_id: int) -> tuple:
        """回滚到上一版本。

        Returns:
            (成功状态, 消息, 回滚后的数据或None)
        """
        if not self.current_user:
            return False, "用户未登录", None

        users = self.load_users()
        for item in users[self.current_user]['passwords']:
            if item['id'] == password_id:
                history = item.get('history', [])
                if not history:
                    return False, "没有可回滚的历史版本", None
                last = history.pop()
                plain = self._decrypt_item(last)
                if plain is None:
                    return False, "历史版本已损坏，无法回滚", None
                item['history'] = history
                item['data'] = CryptoManager.encrypt_data(
                    json.dumps(plain, ensure_ascii=False), self.encryption_key)
                item['updated_at'] = datetime.now().isoformat()
                self.save_users(users)
                return True, "已回滚到上一版本", plain
        return False, "密码不存在", None

    def update_password(self, password_id: int, password_data: dict, force_update: bool = False) -> tuple:
        """更新密码

        Args:
            password_id: 密码ID
            password_data: 新的密码数据
            force_update: 强制更新（忽略重复检查）

        Returns:
            (成功状态, 消息, 重复的密码数据或None)
        """
        if not self.current_user:
            return False, "用户未登录", None

        # 检查唯一性（除非强制更新）
        if not force_update:
            check_result = self.check_password_exists(
                password_data.get('website', ''),
                password_data.get('username', ''),
                exclude_id=password_id
            )

            if check_result['exists']:
                return False, "密码已存在", check_result['password']

        users = self.load_users()
        passwords = users[self.current_user]['passwords']

        for i, item in enumerate(passwords):
            if item['id'] == password_id:
                # 更新前保留旧版本（最多 HISTORY_LIMIT 版），供回滚
                old_plain = self._decrypt_item(item)
                if old_plain is not None:
                    history = item.get('history', [])
                    history.append({
                        'data': CryptoManager.encrypt_data(
                            json.dumps(old_plain, ensure_ascii=False),
                            self.encryption_key),
                        'saved_at': datetime.now().isoformat(),
                    })
                    item['history'] = history[-HISTORY_LIMIT:]

                data_to_encrypt = json.dumps(password_data, ensure_ascii=False)
                encrypted_data = CryptoManager.encrypt_data(data_to_encrypt, self.encryption_key)

                passwords[i]['data'] = encrypted_data
                passwords[i]['updated_at'] = datetime.now().isoformat()
                break

        self.save_users(users)
        return True, "更新成功", None

    def import_passwords(self, file_path: str, export_password: str,
                         merge_mode: bool = True) -> tuple:
        """从导出文件导入密码

        Args:
            file_path: 导入文件路径
            export_password: 导出时设置的口令（v1.0 旧格式备份不需要，传空即可）
            merge_mode: True=合并模式(保留现有密码), False=替换模式(清空现有密码)

        Returns:
            (成功状态, 消息, 重复密码列表)
        """
        if not self.current_user:
            return False, "用户未登录", []

        try:
            # 读取文件
            with open(file_path, encoding='utf-8') as f:
                file_data = json.load(f)

            # 按格式版本选择解密密钥
            fmt = file_data.get('format') if isinstance(file_data, dict) else None
            if fmt == 'SecretBook_Export_v2.0':
                if not export_password:
                    return False, "该备份需要导出时设置的导出口令，请输入后重试", []
                salt = base64.b64decode(file_data['kdf_salt'])
                iterations = file_data.get('iterations', CryptoManager.ITERATIONS)
                key = CryptoManager.derive_key(export_password, salt, iterations)
            elif fmt == 'SecretBook_Export_v1.0':
                # v1.0 旧备份使用用户名派生密钥（历史方案），自动兼容
                key = CryptoManager.generate_legacy_key(self.current_user)
            else:
                return False, "不是有效的密码导出文件", []

            # 解密数据
            try:
                decrypted_json = CryptoManager.decrypt_data(file_data['data'], key)
                import_data = json.loads(decrypted_json)
            except Exception:
                if fmt == 'SecretBook_Export_v2.0':
                    return False, "文件解密失败，导出口令可能不正确或文件已损坏", []
                return False, "文件解密失败，文件可能已损坏或属于其他账号", []

            # 验证数据结构
            if not isinstance(import_data, dict) or 'passwords' not in import_data:
                return False, "导入文件数据格式错误", []

            passwords_to_import = import_data['passwords']
            if not isinstance(passwords_to_import, list):
                return False, "密码数据格式错误", []

            # 获取当前用户数据
            users = self.load_users()

            if not merge_mode:
                # 替换模式：清空现有密码
                users[self.current_user]['passwords'] = []

            # 检查重复密码
            duplicates = []
            valid_passwords = []

            for password_data in passwords_to_import:
                # 移除ID字段，让系统重新分配
                if 'id' in password_data:
                    del password_data['id']

                # 验证必要字段
                if not all(key in password_data for key in ['website', 'username', 'password']):
                    continue

                # 检查是否重复
                check_result = self.check_password_exists(
                    password_data.get('website', ''),
                    password_data.get('username', '')
                )

                if check_result['exists']:
                    duplicates.append({
                        'import_data': password_data,
                        'existing_data': check_result['password']
                    })
                else:
                    valid_passwords.append(password_data)

            # 导入非重复密码
            imported_count = 0
            for password_data in valid_passwords:
                success, _, _ = self.save_password(password_data, force_save=True)
                if success:
                    imported_count += 1

            if duplicates:
                return True, (f"导入完成。成功导入 {imported_count} 条密码，"
                              f"发现 {len(duplicates)} 条重复密码需要处理。"), duplicates
            else:
                return True, f"成功导入 {imported_count} 条密码记录", []

        except FileNotFoundError:
            return False, "文件不存在", []
        except json.JSONDecodeError:
            return False, "文件格式错误，不是有效的JSON文件", []
        except Exception as e:
            return False, f"导入失败: {e!s}", []

    def delete_password(self, password_id: int) -> bool:
        """删除密码"""
        if not self.current_user:
            return False

        users = self.load_users()
        passwords = users[self.current_user]['passwords']

        users[self.current_user]['passwords'] = [
            item for item in passwords if item['id'] != password_id
        ]

        self.save_users(users)
        return True

    def export_passwords(self, file_path: str, export_password: str) -> bool:
        """导出密码到加密文件。

        使用导出时单独设置的口令加密（而非登录派生密钥），因此备份可以
        恢复到任意设备上的任意账号，只要持有导出口令。
        """
        if not self.current_user or not export_password:
            return False

        try:
            # 获取所有密码数据
            passwords = self.get_user_passwords()

            # 创建导出数据结构
            export_data = {
                'version': '1.0',
                'exported_at': datetime.now().isoformat(),
                'user': self.current_user,
                'passwords': passwords
            }

            # 转换为JSON字符串
            json_data = json.dumps(export_data, ensure_ascii=False, indent=2)

            # 使用导出口令 + 独立随机盐加密
            salt = CryptoManager.generate_salt()
            key = CryptoManager.derive_key(export_password, salt)
            encrypted_data = CryptoManager.encrypt_data(json_data, key)

            # 创建最终的导出文件格式
            export_file_data = {
                'format': 'SecretBook_Export_v2.0',
                'kdf_salt': base64.b64encode(salt).decode(),
                'iterations': CryptoManager.ITERATIONS,
                'data': encrypted_data
            }

            # 写入文件
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(export_file_data, f, ensure_ascii=False)

            return True
        except Exception as e:
            print(f"导出失败: {e}")
            return False
