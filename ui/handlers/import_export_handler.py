from datetime import datetime

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QFileDialog, QInputDialog, QLineEdit, QMessageBox

from utils.keepass_import import parse_keepass_csv


class ImportExportHandler(QObject):
    """导入导出处理器"""

    # 信号定义
    passwords_updated = Signal()

    def __init__(self, data_manager, parent_window):
        super().__init__()
        self.data_manager = data_manager
        self.parent_window = parent_window

    def export_passwords(self):
        """导出密码（使用独立导出口令加密，与登录密码无关）"""
        # 从主窗口获取密码数据
        passwords = self.parent_window.passwords

        if not passwords:
            QMessageBox.information(self.parent_window, '提示', '没有密码数据可以导出')
            return

        # 设置导出口令（两次输入确认）
        pwd, ok = QInputDialog.getText(
            self.parent_window,
            '设置导出口令',
            '请设置导出口令（用于加密备份文件，导入时需输入）\n'
            '注意：口令遗忘将无法恢复备份内容：',
            QLineEdit.Password
        )
        if not ok:
            return
        if len(pwd) < 6:
            QMessageBox.warning(self.parent_window, '警告', '导出口令长度至少6位')
            return

        confirm, ok = QInputDialog.getText(
            self.parent_window, '确认导出口令', '请再次输入导出口令：', QLineEdit.Password
        )
        if not ok:
            return
        if confirm != pwd:
            QMessageBox.warning(self.parent_window, '警告', '两次输入的口令不一致')
            return

        file_path, _ = QFileDialog.getSaveFileName(
            self.parent_window,
            '导出密码',
            f'密码导出_{self.data_manager.current_user}_{datetime.now().strftime("%Y%m%d_%H%M%S")}.sbk',
            'SecretBook文件 (*.sbk);;所有文件 (*)'
        )

        if file_path:
            if self.data_manager.export_passwords(file_path, pwd):
                QMessageBox.information(
                    self.parent_window,
                    '导出成功',
                    f'密码已成功导出到:\n{file_path}\n\n'
                    f'注意：导出文件已用导出口令加密，请在其他设备导入时输入相同口令。'
                )
            else:
                QMessageBox.critical(self.parent_window, '导出失败', '导出密码时发生错误，请重试。')

    def import_passwords(self):
        """导入密码"""
        file_path, _ = QFileDialog.getOpenFileName(
            self.parent_window,
            '导入密码',
            '',
            'SecretBook文件 (*.sbk);;所有文件 (*)'
        )

        if file_path:
            # 询问导入模式
            reply = QMessageBox.question(
                self.parent_window,
                '导入模式',
                '请选择导入模式：\n\n'
                '• 点击"Yes"：合并模式（保留现有密码，添加新密码）\n'
                '• 点击"No"：替换模式（清空现有密码，仅保留导入的密码）\n'
                '• 点击"Cancel"：取消导入',
                QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel,
                QMessageBox.Yes
            )

            if reply == QMessageBox.Cancel:
                return

            merge_mode = (reply == QMessageBox.Yes)

            # 询问导出口令（v1.0 旧格式备份可留空）
            export_pwd, ok = QInputDialog.getText(
                self.parent_window,
                '导出口令',
                '请输入导出时设置的口令\n（v1.0 版本导出的旧备份文件可留空）：',
                QLineEdit.Password
            )
            if not ok:
                return

            # 执行导入
            success, message, duplicates = self.data_manager.import_passwords(
                file_path, export_pwd, merge_mode)

            if success:
                if duplicates:
                    # 处理重复密码
                    self.handle_duplicate_passwords(duplicates)
                else:
                    QMessageBox.information(self.parent_window, '导入成功', message)

                # 发射信号通知主窗口刷新
                self.passwords_updated.emit()
            else:
                QMessageBox.critical(self.parent_window, '导入失败', message)

    def import_keepass_csv(self):
        """从 KeePass 导出的 CSV 导入（解析→预览确认→逐条保存）

        解析在 utils/keepass_import（纯逻辑，可测）；这里只做 UI 编排：
        - 保存阶段不强制：与现有库重复的条目跳过并计数，不静默覆盖
        - 全程无明文落盘（解析在内存，保存走 data_manager 加密通道）
        """
        file_path, _ = QFileDialog.getOpenFileName(
            self.parent_window,
            '从 KeePass 导入',
            '',
            'KeePass CSV (*.csv);;所有文件 (*)'
        )
        if not file_path:
            return

        try:
            result = parse_keepass_csv(file_path)
        except ValueError as e:
            QMessageBox.warning(self.parent_window, '解析失败', str(e))
            return

        entries = result['entries']
        if not entries:
            QMessageBox.information(
                self.parent_window, '没有可导入的条目',
                f'解析成功但没有得到有效条目（跳过 {result["skipped"]} 行）。')
            return

        cols = '、'.join(sorted(result['columns']))
        reply = QMessageBox.question(
            self.parent_window,
            '确认导入',
            f'识别到的列：{cols}\n\n'
            f'将导入 {len(entries)} 条密码'
            f'（解析阶段已跳过 {result["skipped"]} 行无效/重复行）。\n'
            f'与现有密码库重复的条目将被跳过。\n\n'
            f'继续导入吗？',
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
        if reply != QMessageBox.Yes:
            return

        saved = duplicate = failed = 0
        for entry in entries:
            ok, _, _ = self.data_manager.save_password(entry)
            if ok:
                saved += 1
            elif '已存在' in _:
                duplicate += 1
            else:
                failed += 1

        summary = f'导入完成：新增 {saved} 条'
        if duplicate:
            summary += f'，与现有库重复跳过 {duplicate} 条'
        if failed:
            summary += f'，失败 {failed} 条'
        summary += f'（解析跳过 {result["skipped"]} 行）。'
        QMessageBox.information(self.parent_window, 'KeePass 导入', summary)
        self.passwords_updated.emit()

    def handle_duplicate_passwords(self, duplicates: list):
        """处理重复密码"""
        for i, duplicate in enumerate(duplicates):
            import_data = duplicate['import_data']
            existing_data = duplicate['existing_data']

            reply = QMessageBox.question(
                self.parent_window,
                f'重复密码 ({i + 1}/{len(duplicates)})',
                f'发现重复密码：\n\n'
                f'应用名：{import_data.get("website", "")}\n'
                f'用户名：{import_data.get("username", "")}\n\n'
                f'现有密码：{existing_data.get("password", "")}\n'
                f'导入密码：{import_data.get("password", "")}\n\n'
                f'是否用导入的密码覆盖现有密码？',
                QMessageBox.Yes | QMessageBox.No | QMessageBox.YesToAll | QMessageBox.NoToAll,
                QMessageBox.No
            )

            if reply == QMessageBox.YesToAll:
                # 覆盖所有剩余重复项
                for remaining_duplicate in duplicates[i:]:
                    self.data_manager.update_password(
                        remaining_duplicate['existing_data']['id'],
                        remaining_duplicate['import_data'],
                        force_update=True
                    )
                break
            elif reply == QMessageBox.NoToAll:
                # 跳过所有剩余重复项
                break
            elif reply == QMessageBox.Yes:
                # 覆盖当前项
                self.data_manager.update_password(
                    existing_data['id'],
                    import_data,
                    force_update=True
                )
            # reply == QMessageBox.No 则跳过当前项
