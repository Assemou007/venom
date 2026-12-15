"""Lancement de l'application desktop Venom (Qt/PySide6)."""

from __future__ import annotations

import argparse
import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QTimer, Signal
from PySide6.QtGui import QAction
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QDialog, QMenu, QMessageBox, QSystemTrayIcon

from venom import __version__, autostart
from venom.config import Config, load_config
from venom.desktop.services import ChatService, ConfirmationBroker, LockedAgent
from venom.desktop.settings import SettingsDialog
from venom.desktop.theme import build_stylesheet, venom_icon
from venom.desktop.voice import VoiceWorker
from venom.desktop.window import VenomWindow
from venom.runtime import build_runtime

logger = logging.getLogger("venom.desktop")
INSTANCE_KEY = f"venom-desktop-{os.getuid()}"


def _setup_logging() -> Path:
    log_dir = Path("~/.local/share/venom").expanduser()
    log_dir.mkdir(parents=True, exist_ok=True)
    path = log_dir / "venom.log"
    handler = RotatingFileHandler(path, maxBytes=2_000_000, backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)
    if sys.stderr is not None:
        stream = logging.StreamHandler()
        stream.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
        root.addHandler(stream)
    return path


class SingleInstance(QObject):
    activated = Signal()

    def __init__(self, key: str, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.server = QLocalServer(self)
        self.server.newConnection.connect(self._accept)
        self.primary = self.server.listen(key)
        if not self.primary:
            socket = QLocalSocket()
            socket.connectToServer(key)
            if socket.waitForConnected(500):
                socket.write(b"show")
                socket.flush()
                socket.waitForBytesWritten(500)
                socket.disconnectFromServer()
            else:
                QLocalServer.removeServer(key)
                self.primary = self.server.listen(key)
                if not self.primary:
                    self.primary = True

    def _accept(self) -> None:
        while self.server.hasPendingConnections():
            connection = self.server.nextPendingConnection()
            if connection is None:
                continue
            if connection.bytesAvailable():
                self._read(connection)
                connection.deleteLater()
                continue
            connection.readyRead.connect(lambda c=connection: self._read(c))
            connection.disconnected.connect(connection.deleteLater)

    def _read(self, connection: QLocalSocket) -> None:
        payload = bytes(connection.readAll()).strip()
        if payload == b"show":
            self.activated.emit()
        connection.disconnectFromServer()


class DesktopApp(QObject):
    def __init__(
        self,
        application: QApplication,
        cfg: Config,
        *,
        background: bool = False,
        voice: bool = True,
    ) -> None:
        super().__init__()
        self.application = application
        self.cfg = cfg
        self.background = background
        self.voice_enabled = voice
        self._quitting = False
        self._hidden_notice_shown = False

        runtime = build_runtime(cfg)
        self.agent = LockedAgent(runtime.agent)
        self.broker = ConfirmationBroker(self)
        self.chat = ChatService(self.agent, self.broker, parent=self)
        self.tray: QSystemTrayIcon | None = None

        self.tray_available = QSystemTrayIcon.isSystemTrayAvailable()
        self.window = VenomWindow(
            cfg,
            self.chat,
            can_hide=self.tray_available,
            voice=voice,
        )
        self.window.ptt_requested.connect(self.listen_now)
        self.window.settings_requested.connect(self.open_settings)
        self.window.hidden.connect(self._on_hidden)
        self.window.quit_requested.connect(self.quit)
        self.broker.requested.connect(self._ask_confirmation)

        self.worker: VoiceWorker | None = None
        if voice:
            self.worker = VoiceWorker(cfg, self.agent, self)
            self.worker.signals.state_changed.connect(self._on_voice_state)
            self.worker.signals.audio_frame.connect(self.window.set_audio)
            self.worker.signals.transcript_ready.connect(self._on_transcript)
            self.worker.signals.answer_ready.connect(self.window.add_bot_message)
            self.worker.signals.failed.connect(self._on_voice_failure)
            self.worker.signals.notice.connect(self.window.add_notice)
            self.worker.signals.action_requested.connect(self._on_session_action)
            self.worker.signals.confirm_requested.connect(self._on_confirm_requested)
            self.worker.start()
        else:
            self.window.set_state("idle", "Mode texte — la voix est désactivée")

        self.tray = self._build_tray()
        if self.tray is not None:
            self.tray.show()

        if not cfg.source:
            QTimer.singleShot(
                600,
                lambda: self.window.add_notice(
                    "Aucune configuration trouvée. Lance « venom setup » "
                    "dans le terminal pour tout régler."
                ),
            )

        if background and self.tray_available:
            self.tray.showMessage(
                "Venom",
                "Venom est en veille. Dis « Hey Venom » pour ouvrir la fenêtre.",
                QSystemTrayIcon.MessageIcon.Information,
                3500,
            )
        else:
            self.window.show_window()

    # ---------------------------------------------------------------------- tray

    def _build_tray(self) -> QSystemTrayIcon | None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return None
        tray = QSystemTrayIcon(venom_icon(64), self)
        menu = QMenu()
        show_action = QAction("Afficher Venom", menu)
        show_action.triggered.connect(lambda: self.window.show_window(focus_chat=True))
        menu.addAction(show_action)
        if self.worker is not None:
            talk = QAction("Parler maintenant", menu)
            talk.triggered.connect(self.listen_now)
            menu.addAction(talk)
        settings = QAction("Réglages…", menu)
        settings.triggered.connect(self.open_settings)
        menu.addAction(settings)
        menu.addSeparator()
        self.autostart_action = QAction("Démarrer avec la session", menu)
        self.autostart_action.setCheckable(True)
        self.autostart_action.setChecked(autostart.is_enabled())
        self.autostart_action.toggled.connect(self._toggle_autostart)
        menu.addAction(self.autostart_action)
        restart = QAction("Redémarrer", menu)
        restart.triggered.connect(self.restart)
        menu.addAction(restart)
        menu.addSeparator()
        quit_action = QAction("Quitter Venom", menu)
        quit_action.triggered.connect(self.quit)
        menu.addAction(quit_action)
        tray.setContextMenu(menu)
        tray.activated.connect(self._tray_activated)
        tray.setToolTip("Venom — dis « Hey Venom »")
        return tray

    def _tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in {
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        }:
            self.window.show_window()

    def _toggle_autostart(self, enabled: bool) -> None:
        try:
            if enabled:
                autostart.enable_autostart()
            else:
                autostart.disable_autostart()
        except Exception as exc:  # noqa: BLE001 - signalé à l'utilisateur
            self.window.add_notice(f"Démarrage automatique : {exc}")
            self.autostart_action.blockSignals(True)
            self.autostart_action.setChecked(not enabled)
            self.autostart_action.blockSignals(False)

    # --------------------------------------------------------------------- voix

    def listen_now(self) -> None:
        if self.worker is None:
            self.window.add_notice("La voix est désactivée. Utilise le chat texte.")
            return
        self.window.show_window()
        self.worker.listen_now()

    def _on_voice_state(self, state: str, detail: str) -> None:
        self.window.set_state(state, detail)
        if state in {"wake", "listening"} and not self.window.isVisible():
            self.window.show_window()
        if state == "error":
            logger.warning("État vocal en erreur : %s", detail)
            if not self.window.isVisible() and self.tray is not None:
                self.tray.showMessage(
                    "Venom — erreur vocale",
                    detail,
                    QSystemTrayIcon.MessageIcon.Warning,
                    5000,
                )

    def _on_transcript(self, text: str) -> None:
        self.window.add_user_message(text)
        if not self.window.isVisible():
            self.window.show_window()

    def _on_voice_failure(self, message: str) -> None:
        logger.error("%s", message)
        self.window.add_notice(message)
        self.window.set_state("error", message)
        if not self.window.isVisible() and self.tray is not None:
            self.tray.showMessage(
                "Venom — voix indisponible",
                message,
                QSystemTrayIcon.MessageIcon.Warning,
                6000,
            )

    def _on_session_action(self, action: str) -> None:
        if action == "hide":
            self.window.hide_window()
        elif action == "quit":
            QTimer.singleShot(350, self.quit)

    def _on_confirm_requested(self, question: str) -> None:
        self.window.show_window()
        answer = QMessageBox.question(
            self.window,
            "Confirmation requise",
            question,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if self.worker is not None:
            self.worker.resolve_confirmation(
                answer == QMessageBox.StandardButton.Yes
            )

    def _ask_confirmation(self, question: str) -> None:
        self.window.show_window()
        answer = QMessageBox.question(
            self.window,
            "Confirmation requise",
            question,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        self.broker.resolve(answer == QMessageBox.StandardButton.Yes)

    def _on_hidden(self) -> None:
        if self.tray is not None and not self._hidden_notice_shown:
            self.tray.showMessage(
                "Venom reste en veille",
                "Dis « Hey Venom » pour rouvrir la fenêtre.",
                QSystemTrayIcon.MessageIcon.Information,
                2500,
            )
            self._hidden_notice_shown = True

    # ------------------------------------------------------------------ réglages

    def open_settings(self) -> None:
        dialog = SettingsDialog(self.cfg, self.window)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        answer = QMessageBox.question(
            self.window,
            "Réglages enregistrés",
            "Redémarrer Venom maintenant pour appliquer les réglages ?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if answer == QMessageBox.StandardButton.Yes:
            QTimer.singleShot(0, self.restart)

    def restart(self) -> None:
        if self._quitting:
            return
        self._quitting = True
        self._shutdown()
        args = [sys.executable]
        if not getattr(sys, "frozen", False):
            args.extend(sys.argv)
        else:
            args.extend(sys.argv[1:])
        QProcess.startDetached(sys.executable, args[1:])
        self.application.quit()

    def quit(self) -> None:
        if self._quitting:
            return
        self._quitting = True
        self._shutdown()
        self.application.quit()

    def _shutdown(self) -> None:
        if getattr(self, "_shutdown_done", False):
            return
        self._shutdown_done = True
        self.broker.cancel()
        if self.worker is not None:
            self.worker.shutdown()
        if self.tray is not None:
            self.tray.hide()
        self.window.prepare_quit()


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="venom-app", description="Venom desktop")
    parser.add_argument("--config", "-c", type=Path, default=None)
    parser.add_argument("--background", action="store_true", help="Démarrer masqué en veille.")
    parser.add_argument("--no-voice", action="store_true", help="Chat texte uniquement.")
    parser.add_argument("--version", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(sys.argv[1:] if argv is None else argv)
    if args.version:
        print(f"Venom {__version__}")
        return 0
    log_path = _setup_logging()
    logger.info("Démarrage de Venom %s", __version__)

    application = QApplication(sys.argv[:1])
    application.setApplicationName("Venom")
    application.setApplicationDisplayName("Venom")
    application.setOrganizationName("Venom")
    application.setDesktopFileName("venom")
    application.setWindowIcon(venom_icon())
    application.setStyle("Fusion")
    application.setStyleSheet(build_stylesheet())
    application.setQuitOnLastWindowClosed(False)

    instance = SingleInstance(INSTANCE_KEY)
    if not instance.primary:
        logger.info("Instance déjà active : demande d'affichage.")
        return 0

    try:
        cfg = load_config(args.config)
    except Exception as exc:  # noqa: BLE001 - affiché dans une boîte
        logger.exception("Configuration invalide")
        QMessageBox.critical(None, "Configuration Venom", str(exc))
        return 1

    try:
        desktop = DesktopApp(
            application,
            cfg,
            background=args.background,
            voice=not args.no_voice,
        )
    except Exception as exc:  # noqa: BLE001 - affiché dans une boîte
        logger.exception("Démarrage impossible")
        QMessageBox.critical(None, "Venom", f"Démarrage impossible :\n{exc}\n\nJournal : {log_path}")
        return 1

    instance.activated.connect(lambda: desktop.window.show_window(focus_chat=True))
    application.aboutToQuit.connect(desktop._shutdown)

    screenshot = os.environ.get("VENOM_DESKTOP_SCREENSHOT", "").strip()
    if screenshot:
        def capture() -> None:
            desktop.window.show_window()
            if os.environ.get("VENOM_DESKTOP_STATE"):
                desktop.window.set_state(os.environ["VENOM_DESKTOP_STATE"])
                desktop.window.set_audio(0.65, 0.55)
            desktop.window.grab().save(screenshot)

        QTimer.singleShot(1200, capture)
    autoclose = os.environ.get("VENOM_DESKTOP_AUTOCLOSE_MS", "").strip()
    if autoclose.isdigit():
        QTimer.singleShot(int(autoclose), desktop.quit)

    code = application.exec()
    logger.info("Arrêt de Venom (code %s)", code)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
