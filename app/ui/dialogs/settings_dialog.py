"""Settings dialog: edits a copy of Settings; the caller applies the result on OK."""

import sys
from collections.abc import Callable
from dataclasses import replace

from PySide6.QtGui import QColor, QFont, QKeySequence
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFontComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QKeySequenceEdit,
    QLabel,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)
from PySide6.QtCore import Qt

from app.core.constants import INTERVAL_RANGE, WIDGET_WIDTH_RANGE
from app.services.settings_service import FONT_SIZE_RANGE, SPEECH_RATE_RANGE, Settings

ALL_TOPICS = "All topics"
DEFAULT_VOICE = "System default"
_SPEECH_SETTINGS = (
    "System Settings → Accessibility → Spoken Content"
    if sys.platform == "darwin"
    else "Windows Settings → Time & language → Speech"
)


class _ColorButton(QPushButton):
    def __init__(self, color: str) -> None:
        super().__init__()
        self.setFixedWidth(90)
        self.set_color(color)
        self.clicked.connect(self._choose)

    def set_color(self, color: str) -> None:
        self.color = color
        text = "#000000" if QColor(color).lightness() > 128 else "#ffffff"
        self.setText(color)
        self.setStyleSheet(f"background: {color}; color: {text};")

    def _choose(self) -> None:
        chosen = QColorDialog.getColor(QColor(self.color), self, "Choose colour")
        if chosen.isValid():
            self.set_color(chosen.name())


class _HotkeyEdit(QKeySequenceEdit):
    def __init__(self, text: str) -> None:
        super().__init__(QKeySequence.fromString(text, QKeySequence.SequenceFormat.PortableText))
        self.setMaximumSequenceLength(1)
        self.setClearButtonEnabled(True)

    def text(self) -> str:
        return self.keySequence().toString(QKeySequence.SequenceFormat.PortableText)


class SettingsDialog(QDialog):
    def __init__(
        self,
        settings: Settings,
        topics: list[str],
        voices: list[str] | None = None,
        preview_voice: Callable[[str, int], None] | None = None,
        hotkeys_supported: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        """voices: installed English voices (empty = speech unavailable);
        preview_voice(voice, rate) speaks a sample for the Test button;
        hotkeys_supported: False where global hotkeys are not implemented (e.g. macOS)."""
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self._original = settings

        # Rotation
        self.interval = QSpinBox(minimum=INTERVAL_RANGE[0], maximum=INTERVAL_RANGE[1], suffix=" s")
        self.topic = QComboBox()
        self.topic.addItem(ALL_TOPICS)
        self.topic.addItems(topics)

        # Appearance
        self.opacity = QSlider(Qt.Orientation.Horizontal, minimum=0, maximum=100)
        opacity_label = QLabel()
        self.opacity.valueChanged.connect(lambda v: opacity_label.setText(f"{v} %"))
        opacity_row = QHBoxLayout()
        opacity_row.addWidget(self.opacity)
        opacity_row.addWidget(opacity_label)
        self.widget_width = QSpinBox(minimum=WIDGET_WIDTH_RANGE[0], maximum=WIDGET_WIDTH_RANGE[1], suffix=" px")
        self.widget_width.setSingleStep(20)
        self.font_family = QFontComboBox()
        self.word_size = QSpinBox(minimum=FONT_SIZE_RANGE[0], maximum=FONT_SIZE_RANGE[1], suffix=" pt")
        self.meaning_size = QSpinBox(minimum=FONT_SIZE_RANGE[0], maximum=FONT_SIZE_RANGE[1], suffix=" pt")
        self.word_color = _ColorButton(settings.word_color)
        self.meaning_color = _ColorButton(settings.meaning_color)
        self.show_pronunciation = QCheckBox("Show pronunciation (IPA) under the word")

        # Speech
        voices = voices or []
        self.voice = QComboBox()
        self.voice.addItem(DEFAULT_VOICE)
        self.voice.addItems(voices)
        self.speech_rate = QSlider(Qt.Orientation.Horizontal, minimum=SPEECH_RATE_RANGE[0], maximum=SPEECH_RATE_RANGE[1])
        rate_label = QLabel()
        self.speech_rate.valueChanged.connect(
            lambda v: rate_label.setText("normal" if v == 0 else ("slower" if v < 0 else "faster"))
        )
        test = QPushButton("Test")
        test.clicked.connect(lambda: preview_voice and preview_voice(self._voice_name(), self.speech_rate.value()))
        rate_row = QHBoxLayout()
        rate_row.addWidget(self.speech_rate)
        rate_row.addWidget(rate_label)
        rate_row.addWidget(test)
        self.speak_automatically = QCheckBox("Speak each new word when it appears")
        speech_rows: list[tuple[str, object]] = [
            ("Voice", self.voice),
            ("Speed", rate_row),
            ("", self.speak_automatically),
        ]
        if not voices:
            for w in (self.voice, self.speech_rate, test, self.speak_automatically):
                w.setEnabled(False)
            note = QLabel(f"No English voice found. Add one in {_SPEECH_SETTINGS}.")
            note.setWordWrap(True)
            speech_rows.append(("", note))

        # Behaviour
        self.always_on_top = QCheckBox("Keep the widget above other windows")
        self.click_through = QCheckBox("Clicks pass through the widget (turn off from the tray or hotkey)")

        # Hotkeys
        self.hotkey_next = _HotkeyEdit(settings.hotkey_next)
        self.hotkey_click_through = _HotkeyEdit(settings.hotkey_click_through)
        self.hotkey_show_hide = _HotkeyEdit(settings.hotkey_show_hide)
        self.hotkey_speak = _HotkeyEdit(settings.hotkey_speak)
        hotkey_edits = (self.hotkey_next, self.hotkey_click_through, self.hotkey_show_hide, self.hotkey_speak)
        hotkey_rows: list[tuple[str, object]] = [
            ("Next word", self.hotkey_next),
            ("Toggle click-through", self.hotkey_click_through),
            ("Show / hide widget", self.hotkey_show_hide),
            ("Speak word", self.hotkey_speak),
        ]
        if not hotkeys_supported:
            for edit in hotkey_edits:
                edit.setEnabled(False)  # values are kept, so settings stay portable between PCs
            note = QLabel("Global hotkeys are only available on Windows for now; use the ⚙ menu.")
            note.setWordWrap(True)
            hotkey_rows.append(("", note))

        def group(title: str, rows: list[tuple[str, object]]) -> QGroupBox:
            box = QGroupBox(title)
            form = QFormLayout(box)
            for label, field in rows:
                form.addRow(label, field)
            return box

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
            | QDialogButtonBox.StandardButton.RestoreDefaults
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        buttons.button(QDialogButtonBox.StandardButton.RestoreDefaults).clicked.connect(
            lambda: self._load(replace(Settings(), position=self._original.position))
        )

        layout = QVBoxLayout(self)
        layout.addWidget(group("Rotation", [("Change word every", self.interval), ("Topic", self.topic)]))
        layout.addWidget(
            group(
                "Appearance",
                [
                    ("Background opacity", opacity_row),
                    ("Widget width", self.widget_width),
                    ("Font", self.font_family),
                    ("Word size", self.word_size),
                    ("Meaning size", self.meaning_size),
                    ("Word colour", self.word_color),
                    ("Meaning colour", self.meaning_color),
                    ("", self.show_pronunciation),
                ],
            )
        )
        layout.addWidget(group("Speech", speech_rows))
        layout.addWidget(group("Behaviour", [("", self.always_on_top), ("", self.click_through)]))
        layout.addWidget(group("Global hotkeys", hotkey_rows))
        layout.addWidget(buttons)
        self._load(settings)

    def _load(self, s: Settings) -> None:
        self.interval.setValue(s.interval_seconds)
        index = self.topic.findText(s.topic) if s.topic else 0
        self.topic.setCurrentIndex(max(index, 0))
        self.opacity.setValue(s.background_opacity)
        self.widget_width.setValue(s.widget_width)
        self.font_family.setCurrentFont(QFont(s.font_family))
        self.word_size.setValue(s.word_font_size)
        self.meaning_size.setValue(s.meaning_font_size)
        self.word_color.set_color(s.word_color)
        self.meaning_color.set_color(s.meaning_color)
        self.always_on_top.setChecked(s.always_on_top)
        self.click_through.setChecked(s.click_through)
        self.show_pronunciation.setChecked(s.show_pronunciation)
        self.voice.setCurrentIndex(max(self.voice.findText(s.voice), 0) if s.voice else 0)
        self.speech_rate.setValue(s.speech_rate)
        self.speak_automatically.setChecked(s.speak_automatically)
        for edit, text in (
            (self.hotkey_next, s.hotkey_next),
            (self.hotkey_click_through, s.hotkey_click_through),
            (self.hotkey_show_hide, s.hotkey_show_hide),
            (self.hotkey_speak, s.hotkey_speak),
        ):
            edit.setKeySequence(QKeySequence.fromString(text, QKeySequence.SequenceFormat.PortableText))

    def _voice_name(self) -> str:
        return "" if self.voice.currentIndex() <= 0 else self.voice.currentText()

    def result_settings(self) -> Settings:
        topic = self.topic.currentText()
        return replace(
            self._original,
            interval_seconds=self.interval.value(),
            topic=None if self.topic.currentIndex() == 0 else topic,
            background_opacity=self.opacity.value(),
            widget_width=self.widget_width.value(),
            font_family=self.font_family.currentFont().family(),
            word_font_size=self.word_size.value(),
            meaning_font_size=self.meaning_size.value(),
            word_color=self.word_color.color,
            meaning_color=self.meaning_color.color,
            always_on_top=self.always_on_top.isChecked(),
            click_through=self.click_through.isChecked(),
            hotkey_next=self.hotkey_next.text(),
            hotkey_click_through=self.hotkey_click_through.text(),
            hotkey_show_hide=self.hotkey_show_hide.text(),
            hotkey_speak=self.hotkey_speak.text(),
            show_pronunciation=self.show_pronunciation.isChecked(),
            voice=self._voice_name() if self.voice.count() > 1 else self._original.voice,
            speech_rate=self.speech_rate.value(),
            speak_automatically=self.speak_automatically.isChecked(),
        )
