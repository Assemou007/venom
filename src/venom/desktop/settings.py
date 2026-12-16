"""Réglages natifs : fournisseur, modèle, clé API, voix et démarrage auto."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from venom import autostart, secrets
from venom.config import Config, save_config
from venom.llm.catalog import (
    PRESETS,
    canonical_provider,
    default_model,
    list_models,
    preset_for,
)


class SettingsDialog(QDialog):
    def __init__(self, cfg: Config, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self.setWindowTitle("Réglages — Venom")
        self.setMinimumWidth(560)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        title = QLabel("Réglages")
        title.setObjectName("DialogTitle")
        layout.addWidget(title)
        subtitle = QLabel(
            "Les clés API sont conservées dans le trousseau système, jamais dans le YAML."
        )
        subtitle.setObjectName("StateDetail")
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)

        layout.addWidget(self._build_llm_group())
        layout.addWidget(self._build_voice_group())
        layout.addWidget(self._build_startup_group())

        self.status = QLabel("")
        self.status.setObjectName("Hint")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._provider_changed(self.provider.currentText())
        self._load_values()

    # ------------------------------------------------------------------ groupes

    def _build_llm_group(self) -> QGroupBox:
        group = QGroupBox("MODÈLE")
        form = QFormLayout(group)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        form.setSpacing(9)

        self.provider = QComboBox()
        for key, preset in PRESETS.items():
            self.provider.addItem(preset.label, key)
        self.provider.currentIndexChanged.connect(
            lambda _index: self._provider_changed(
                self.provider.currentData()
            )
        )
        form.addRow("Fournisseur", self.provider)

        self.base_url = QLineEdit()
        self.base_url.setPlaceholderText("https://…/v1 ou http://127.0.0.1:11434")
        form.addRow("URL", self.base_url)

        model_row = QHBoxLayout()
        self.model = QComboBox()
        self.model.setEditable(True)
        self.model.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        model_row.addWidget(self.model, 1)
        self.load_models_button = QPushButton("Lister")
        self.load_models_button.setToolTip("Interroge le fournisseur pour lister les modèles.")
        self.load_models_button.clicked.connect(self._list_models)
        model_row.addWidget(self.load_models_button)
        wrapper = QWidget()
        wrapper.setLayout(model_row)
        form.addRow("Modèle", wrapper)

        self.api_key = QLineEdit()
        self.api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key.setPlaceholderText("Laisser vide pour conserver la clé enregistrée")
        form.addRow("Clé API", self.api_key)

        self.key_state = QLabel("")
        self.key_state.setObjectName("Hint")
        form.addRow("", self.key_state)

        hint = QLabel(
            "En ligne, le prompt, les réponses et les résultats d'outils quittent "
            "la machine. Whisper et Piper restent locaux. Les abonnements ChatGPT "
            "Plus et Claude Pro ne fournissent pas de clé API : utilise une clé API "
            "facturée à l'usage, ou OpenRouter pour accéder à Claude et GPT."
        )
        hint.setObjectName("Hint")
        hint.setWordWrap(True)
        form.addRow("", hint)
        return group

    def _build_voice_group(self) -> QGroupBox:
        group = QGroupBox("VOIX")
        form = QFormLayout(group)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        self.wake_enabled = QCheckBox("Écouter « Hey Venom » en continu")
        form.addRow("Réveil", self.wake_enabled)
        self.tts_enabled = QCheckBox("Lire les réponses avec Piper")
        form.addRow("Synthèse", self.tts_enabled)
        self.stt_model = QComboBox()
        self.stt_model.addItems(["base-fr", "tiny", "base", "small", "medium"])
        self.stt_model.setEditable(False)
        form.addRow("Transcription", self.stt_model)
        note = QLabel(
            "Le mot de réveil et la transcription restent locaux. Le micro "
            "n'est jamais envoyé au fournisseur en ligne. `base-fr` est le "
            "meilleur compromis vitesse/précision en français sur ce CPU."
        )
        note.setObjectName("Hint")
        note.setWordWrap(True)
        form.addRow("", note)
        return group

    def _build_startup_group(self) -> QGroupBox:
        group = QGroupBox("DÉMARRAGE")
        layout = QVBoxLayout(group)
        self.autostart_enabled = QCheckBox("Lancer Venom en veille à l'ouverture de session")
        layout.addWidget(self.autostart_enabled)
        return group

    # ------------------------------------------------------------------- valeurs

    def _set_provider(self, key: str) -> None:
        key = canonical_provider(key)
        index = self.provider.findData(key)
        if index >= 0:
            self.provider.setCurrentIndex(index)

    def _load_values(self) -> None:
        provider = canonical_provider(self.cfg.llm.provider)
        self._set_provider(provider)
        self.base_url.setText(self.cfg.llm.base_url)
        self.model.setCurrentText(self.cfg.llm.model)
        self.wake_enabled.setChecked(
            self.cfg.voice.wake_engine.lower() not in {"", "off", "none", "disabled"}
        )
        self.tts_enabled.setChecked(self.cfg.tts.engine.lower() not in {"", "none", "off"})
        self.stt_model.setCurrentText(self.cfg.stt.model)
        self.autostart_enabled.setChecked(autostart.is_enabled())
        self._update_key_state()

    def _update_key_state(self) -> None:
        provider = canonical_provider(self.provider.currentData() or self.provider.currentText())
        stored = secrets.get_api_key(provider)
        if stored:
            self.key_state.setText("Une clé est enregistrée dans le trousseau.")
        elif preset_for(provider) and preset_for(provider).requires_key:
            self.key_state.setText("Aucune clé enregistrée pour ce fournisseur.")
        else:
            self.key_state.setText("Aucune clé requise pour ce fournisseur.")

    def _provider_changed(self, key: str | None) -> None:
        key = canonical_provider(key or "")
        preset = preset_for(key)
        if preset is None:
            return
        if preset.base_url:
            self.base_url.setText(preset.base_url)
        self.base_url.setEnabled(key != "ollama")
        self.model.setCurrentText(default_model(key))
        self._update_key_state()

    def _current_key(self) -> str | None:
        typed = self.api_key.text().strip()
        if typed:
            return typed
        provider = canonical_provider(self.provider.currentData() or self.provider.currentText())
        return secrets.get_api_key(provider)

    def _list_models(self) -> None:
        provider = canonical_provider(self.provider.currentData() or self.provider.currentText())
        self.status.setText("Interrogation du fournisseur…")
        self.load_models_button.setEnabled(False)
        try:
            models = list_models(provider, self.base_url.text(), self._current_key())
        except Exception as exc:  # noqa: BLE001 - affiché dans le dialogue
            self.status.setText(str(exc))
            self.load_models_button.setEnabled(True)
            return
        self.load_models_button.setEnabled(True)
        if not models:
            self.status.setText("Aucun modèle renvoyé par le fournisseur.")
            return
        current = self.model.currentText()
        self.model.clear()
        self.model.addItems(models)
        if current:
            self.model.setCurrentText(current)
        self.status.setText(f"{len(models)} modèles disponibles.")

    # --------------------------------------------------------------------- save

    def _save(self) -> None:
        provider = canonical_provider(self.provider.currentData() or self.provider.currentText())
        base_url = self.base_url.text().strip()
        model = self.model.currentText().strip()
        if not model:
            QMessageBox.warning(self, "Modèle manquant", "Choisis un modèle.")
            return
        if not base_url:
            QMessageBox.warning(self, "URL manquante", "Renseigne l'URL du fournisseur.")
            return

        self.cfg.llm.provider = provider
        self.cfg.llm.base_url = base_url
        self.cfg.llm.model = model
        preset = preset_for(provider)
        if preset and preset.api_key_env:
            self.cfg.llm.api_key_env = preset.api_key_env

        typed_key = self.api_key.text().strip()
        key_warning = ""
        if typed_key:
            if secrets.set_api_key(provider, typed_key):
                self.api_key.clear()
            elif preset and preset.requires_key:
                key_warning = (
                    "La clé n'a pas pu être écrite dans le trousseau. "
                    "Exporte-la dans l'environnement avant de lancer Venom."
                )
        elif preset and preset.requires_key and not secrets.get_api_key(provider):
            key_warning = (
                f"Aucune clé enregistrée pour {provider}. "
                f"Renseigne-la dans Réglages ou exporte {preset.api_key_env} "
                "avant de relancer Venom."
            )

        self.cfg.voice.wake_engine = "vosk" if self.wake_enabled.isChecked() else "off"
        self.cfg.tts.engine = "piper" if self.tts_enabled.isChecked() else "none"
        self.cfg.stt.model = self.stt_model.currentText()

        try:
            save_config(self.cfg)
        except Exception as exc:  # noqa: BLE001 - affiché dans le dialogue
            QMessageBox.critical(self, "Enregistrement impossible", str(exc))
            return

        try:
            if self.autostart_enabled.isChecked():
                autostart.enable_autostart()
            else:
                autostart.disable_autostart()
        except Exception as exc:  # noqa: BLE001 - non bloquant
            key_warning = f"{key_warning}\nDémarrage auto : {exc}".strip()

        if key_warning:
            QMessageBox.warning(self, "Réglages", key_warning)
        self.accept()
