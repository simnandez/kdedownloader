#!/usr/bin/env python3
import os
import sys
import gettext
import urllib.request
import json
import subprocess
import re
from PyQt6.QtCore import QProcess, QSettings, QStandardPaths, Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
    QLineEdit, QPushButton, QTextEdit, QComboBox, QMessageBox, 
    QFileDialog, QProgressBar, QGroupBox
)

# Configuración de localización (gettext)
LOCALE_DIR = os.path.join(os.path.dirname(__file__), "locale")
if not os.path.exists(LOCALE_DIR):
    LOCALE_DIR = "/usr/share/kdownloader/locale"

def setup_i18n(lang="es"):
    try:
        trans = gettext.translation("kdownloader", localedir=LOCALE_DIR, languages=[lang])
        trans.install()
        return trans.gettext
    except Exception:
        return lambda s: s

_ = setup_i18n("es")

MODERN_STYLE = """
QWidget {
    font-family: "Noto Sans", "Segoe UI", sans-serif;
    font-size: 13px;
}
QGroupBox {
    font-weight: bold;
    border: 1px solid palette(mid);
    border-radius: 8px;
    margin-top: 10px;
    padding-top: 12px;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    padding: 0 8px;
}
QLineEdit, QComboBox {
    padding: 6px 10px;
    border: 1px solid palette(mid);
    border-radius: 6px;
    background-color: palette(base);
    color: palette(text);
}
QLineEdit:focus, QComboBox:focus {
    border: 1px solid palette(highlight);
}

/* Fix para el menú desplegable emergente de los QComboBox */
QComboBox QAbstractItemView {
    border: 1px solid palette(mid);
    border-radius: 6px;
    background-color: palette(base);
    color: palette(text);
    selection-background-color: palette(highlight);
    selection-color: palette(highlighted-text);
    padding: 4px;
    outline: 0px;
}
QComboBox::drop-down {
    border: none;
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 24px;
}

QPushButton {
    padding: 6px 14px;
    border-radius: 6px;
    border: 1px solid palette(mid);
    background-color: palette(button);
    color: palette(button-text);
}
QPushButton:hover {
    background-color: palette(highlight);
    color: palette(highlighted-text);
    border-color: palette(highlight);
}
QPushButton#downloadBtn {
    background-color: palette(highlight);
    color: palette(highlighted-text);
    font-weight: bold;
    font-size: 14px;
    padding: 10px;
    border: none;
}
QPushButton#downloadBtn:disabled {
    opacity: 0.5;
}
QProgressBar {
    border: 1px solid palette(mid);
    border-radius: 6px;
    text-align: center;
    background-color: palette(base);
    color: palette(text);
}
QProgressBar::chunk {
    background-color: palette(highlight);
    border-radius: 5px;
}
QTextEdit {
    border: 1px solid palette(mid);
    border-radius: 6px;
    background-color: palette(base);
    color: palette(text);
    font-family: "Hack", "Monospace", monospace;
    font-size: 11px;
}
"""

class KDownloader(QWidget):
    def __init__(self):
        super().__init__()
        
        self.settings = QSettings("Simnandez", "KDownloader")
        
        default_music_dir = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.MusicLocation)
        if not default_music_dir:
            default_music_dir = os.path.expanduser("~/Music")
            
        self.download_dir = self.settings.value("download_dir", default_music_dir, type=str)
        if not os.path.exists(self.download_dir):
            os.makedirs(self.download_dir, exist_ok=True)

        # Cargar opciones de descarga guardadas
        self.last_format = self.settings.value("format", "mp3", type=str)
        self.last_quality = self.settings.value("quality", "0", type=str)

        self.ytdlp_path = "/usr/local/bin/yt-dlp"
        self.current_lang = self.settings.value("language", "es", type=str)
        
        global _
        _ = setup_i18n(self.current_lang)

        self.setStyleSheet(MODERN_STYLE)
        self.init_ui()
        self.check_clipboard_on_startup()
        self.check_ytdlp_installation()

    def init_ui(self):
        self.setWindowTitle(_("KDE YouTube Downloader"))
        self.setWindowIcon(QIcon.fromTheme("download", QIcon.fromTheme("get-hot-new-stuff")))
        self.resize(680, 580)
        
        main_layout = QVBoxLayout()
        main_layout.setSpacing(12)
        main_layout.setContentsMargins(16, 16, 16, 16)

        # Header: Título e Idioma
        header_layout = QHBoxLayout()
        header_title = QLabel(_("<b>KDownloader</b>"))
        header_title.setStyleSheet("font-size: 16px; color: palette(highlight);")
        
        self.lang_combo = QComboBox()
        self.lang_combo.addItem(QIcon.fromTheme("preferences-desktop-locale"), "Español", "es")
        self.lang_combo.addItem(QIcon.fromTheme("preferences-desktop-locale"), "English", "en")
        
        idx = self.lang_combo.findData(self.current_lang)
        if idx >= 0:
            self.lang_combo.setCurrentIndex(idx)
        self.lang_combo.currentIndexChanged.connect(self.change_language)

        header_layout.addWidget(header_title)
        header_layout.addStretch()
        header_layout.addWidget(QLabel(_("Language:")))
        header_layout.addWidget(self.lang_combo)
        main_layout.addLayout(header_layout)

        # Grupo 1: Enlace de entrada
        url_group = QGroupBox(_("Video Source"))
        url_layout = QHBoxLayout()
        
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText(_("Paste video link here..."))
        
        self.paste_btn = QPushButton(_("Paste"))
        self.paste_btn.setIcon(QIcon.fromTheme("edit-paste"))
        self.paste_btn.clicked.connect(self.paste_from_clipboard)

        self.chrome_btn = QPushButton(_("From Chrome"))
        self.chrome_btn.setIcon(QIcon.fromTheme("web-browser", QIcon.fromTheme("google-chrome")))
        self.chrome_btn.setToolTip(_("Capture URL from active playback in Chrome via D-Bus"))
        self.chrome_btn.clicked.connect(self.capture_from_mpris)

        url_layout.addWidget(self.url_input)
        url_layout.addWidget(self.paste_btn)
        url_layout.addWidget(self.chrome_btn)
        url_group.setLayout(url_layout)
        main_layout.addWidget(url_group)

        # Grupo 2: Opciones de formato y directorio
        opts_group = QGroupBox(_("Download Options"))
        opts_layout = QVBoxLayout()
        
        row1 = QHBoxLayout()
        self.format_combo = QComboBox()
        self.format_combo.addItem(QIcon.fromTheme("audio-x-generic"), "MP3 (Audio)", "mp3")
        self.format_combo.addItem(QIcon.fromTheme("video-x-generic"), "MP4 (Video)", "mp4")
        
        # Restaurar formato seleccionado previamente
        fmt_idx = self.format_combo.findData(self.last_format)
        if fmt_idx >= 0:
            self.format_combo.setCurrentIndex(fmt_idx)

        self.quality_combo = QComboBox()

        # Conectar señales tras inicializar ambos combos
        self.format_combo.currentIndexChanged.connect(self.on_format_changed)
        self.quality_combo.currentIndexChanged.connect(self.on_quality_changed)

        row1.addWidget(QLabel(_("Format:")))
        row1.addWidget(self.format_combo)
        row1.addWidget(QLabel(_("Quality:")))
        row1.addWidget(self.quality_combo)
        row1.addStretch()

        row2 = QHBoxLayout()
        self.dir_input = QLineEdit(self.download_dir)
        self.dir_input.setReadOnly(True)
        self.browse_btn = QPushButton(_("Browse..."))
        self.browse_btn.setIcon(QIcon.fromTheme("folder-open"))
        self.browse_btn.clicked.connect(self.select_directory)

        row2.addWidget(QLabel(_("Save to:")))
        row2.addWidget(self.dir_input)
        row2.addWidget(self.browse_btn)

        opts_layout.addLayout(row1)
        opts_layout.addLayout(row2)
        opts_group.setLayout(opts_layout)
        main_layout.addWidget(opts_group)

        # Botón Principal de Descarga
        self.download_btn = QPushButton(_("Convert to MP3"))
        self.download_btn.setObjectName("downloadBtn")
        self.download_btn.setIcon(QIcon.fromTheme("download"))
        self.download_btn.clicked.connect(self.start_download)
        main_layout.addWidget(self.download_btn)

        # Grupo 3: Barra de progreso y Consola
        progress_group = QGroupBox(_("Progress"))
        progress_layout = QVBoxLayout()
        
        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(True)
        
        self.log_area = QTextEdit()
        self.log_area.setReadOnly(True)
        self.log_area.setMaximumHeight(130)

        progress_layout.addWidget(self.progress_bar)
        progress_layout.addWidget(self.log_area)
        progress_group.setLayout(progress_layout)
        main_layout.addWidget(progress_group)

        self.setLayout(main_layout)
        
        # Poblado inicial de calidades según formato restaurado
        self.on_format_changed()

    def on_format_changed(self):
        self.quality_combo.blockSignals(True)
        self.quality_combo.clear()
        
        fmt = self.format_combo.currentData()
        if fmt:
            self.settings.setValue("format", fmt)
            self.last_format = fmt

        if fmt == "mp3":
            self.quality_combo.addItem(_("320 kbps (Best)"), "0")
            self.quality_combo.addItem(_("192 kbps (Medium)"), "5")
            self.quality_combo.addItem(_("128 kbps (Low)"), "9")
            self.download_btn.setText(_("Convert to MP3"))
        else:
            self.quality_combo.addItem(_("Best Quality"), "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best")
            self.quality_combo.addItem(_("720p HD"), "bestvideo[height<=720][ext=mp4]+bestaudio[ext=m4a]/best[height<=720]")
            self.quality_combo.addItem(_("480p SD"), "bestvideo[height<=480][ext=mp4]+bestaudio[ext=m4a]/best[height<=480]")
            self.download_btn.setText(_("Download Video"))

        # Restaurar calidad si coincide con la opción actual, o seleccionar la primera por defecto
        q_idx = self.quality_combo.findData(self.last_quality)
        if q_idx >= 0:
            self.quality_combo.setCurrentIndex(q_idx)
        else:
            self.quality_combo.setCurrentIndex(0)

        self.quality_combo.blockSignals(False)
        self.on_quality_changed()

    def on_quality_changed(self):
        quality_val = self.quality_combo.currentData()
        if quality_val:
            self.last_quality = quality_val
            self.settings.setValue("quality", quality_val)

    def is_youtube_url(self, text):
        return "youtube.com/" in text or "youtu.be/" in text

    def check_clipboard_on_startup(self):
        clipboard = QApplication.clipboard()
        text = clipboard.text().strip()
        if self.is_youtube_url(text):
            self.url_input.setText(text)
            self.append_log(_("📋 YouTube URL detected in clipboard."))

    def paste_from_clipboard(self):
        clipboard = QApplication.clipboard()
        text = clipboard.text().strip()
        if text:
            self.url_input.setText(text)
            if self.is_youtube_url(text):
                self.append_log(_("📋 YouTube URL pasted from clipboard."))
        else:
            QMessageBox.information(self, _("Clipboard"), _("Clipboard is empty."))

    def capture_from_mpris(self):
        try:
            cmd_list = [
                "dbus-send", "--session", "--dest=org.freedesktop.DBus",
                "--type=method_call", "--print-reply",
                "/org/freedesktop/DBus", "org.freedesktop.DBus.ListNames"
            ]
            res = subprocess.run(cmd_list, capture_output=True, text=True)
            
            services = [line.split('"')[1] for line in res.stdout.splitlines() if "org.mpris.MediaPlayer2." in line]
            found_url = None

            for service in services:
                cmd_meta = [
                    "dbus-send", "--session", "--print-reply",
                    f"--dest={service}", "/org/mpris/MediaPlayer2",
                    "org.freedesktop.DBus.Properties.Get",
                    "string:org.mpris.MediaPlayer2.Player", "string:Metadata"
                ]
                meta_res = subprocess.run(cmd_meta, capture_output=True, text=True)
                urls = re.findall(r'https?://(?:www\.)?(?:youtube\.com/watch\?v=|youtu\.be/)[^\s"]+', meta_res.stdout)
                if urls:
                    found_url = urls[0]
                    break

            if found_url:
                self.url_input.setText(found_url)
                self.append_log(_("🎵 YouTube URL captured from Chrome (D-Bus): %s") % found_url)
            else:
                self.append_log(_("⚠️ No active YouTube video detected in Chrome via D-Bus."))
                QMessageBox.information(
                    self, 
                    _("D-Bus MPRIS"), 
                    _("No active YouTube video detected in Chrome or browser.\nMake sure the video is playing or paused in Chrome.")
                )
        except Exception as e:
            self.append_log(_("❌ D-Bus query error: %s") % str(e))

    def change_language(self, index):
        lang_code = self.lang_combo.itemData(index)
        self.current_lang = lang_code
        self.settings.setValue("language", lang_code)
        global _
        _ = setup_i18n(lang_code)
        QMessageBox.information(
            self, 
            "KDownloader", 
            "Reinicia la aplicación para aplicar todos los cambios de idioma / Restart the application to apply language changes."
        )

    def select_directory(self):
        chosen_dir = QFileDialog.getExistingDirectory(
            self, 
            _("Select Download Directory"), 
            self.download_dir
        )
        if chosen_dir:
            self.download_dir = chosen_dir
            self.dir_input.setText(chosen_dir)
            self.settings.setValue("download_dir", chosen_dir)

    def append_log(self, text):
        self.log_area.append(text)

    def check_ytdlp_installation(self):
        if not os.path.exists(self.ytdlp_path):
            self.append_log(_("⚠️ yt-dlp not detected in /usr/local/bin/. Preparing download..."))
            self.install_or_update_ytdlp()
        else:
            self.append_log(_("💡 yt-dlp correctly detected in: %s") % self.ytdlp_path)
            self.check_ytdlp_updates()

    def check_ytdlp_updates(self):
        try:
            res = subprocess.run([self.ytdlp_path, "--version"], capture_output=True, text=True)
            installed_ver = res.stdout.strip()
            self.append_log(_("🔍 Installed version: %s") % installed_ver)

            req = urllib.request.Request("https://api.github.com/repos/yt-dlp/yt-dlp/releases/latest", headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req) as response:
                data = json.loads(response.read().decode())
                latest_ver = data["tag_name"]

            if installed_ver != latest_ver:
                self.append_log(_("🔄 New version available (%s). Updating from %s...") % (latest_ver, installed_ver))
                self.install_or_update_ytdlp()
            else:
                self.append_log(_("✅ yt-dlp is up to date (%s).") % installed_ver)
        except Exception as e:
            self.append_log(_("⚠️ Could not check for updates: %s") % str(e))

    def install_or_update_ytdlp(self):
        tmp_path = "/tmp/yt-dlp"
        url = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp"
        self.append_log(_("⬇️ Downloading executable from GitHub..."))
        try:
            urllib.request.urlretrieve(url, tmp_path)
            os.chmod(tmp_path, 0o755)
        except Exception as e:
            self.append_log(_("❌ Error during download: %s") % str(e))
            QMessageBox.critical(self, _("Network Error"), _("Could not download the file:\n%s") % str(e))
            return

        self.append_log(_("🔐 Requesting permissions to install in /usr/local/bin/..."))
        
        cmd = f"pkexec sh -c 'mv {tmp_path} /usr/local/bin/yt-dlp && chmod 755 /usr/local/bin/yt-dlp'"
        if os.system("which pkexec > /dev/null 2>&1") != 0:
            cmd = f"kdesu sh -c 'mv {tmp_path} /usr/local/bin/yt-dlp && chmod 755 /usr/local/bin/yt-dlp'"

        res = os.system(cmd)
        if res == 0:
            self.append_log(_("✅ yt-dlp successfully installed in /usr/local/bin/yt-dlp."))
            QMessageBox.information(self, _("Success"), _("yt-dlp has been installed correctly."))
        else:
            self.append_log(_("❌ Error: Authentication cancelled or installation failed."))
            QMessageBox.critical(self, _("Error"), _("Could not move yt-dlp to /usr/local/bin/."))

    def start_download(self):
        url = self.url_input.text().strip()
        if not url:
            QMessageBox.warning(self, _("Empty Field"), _("Please enter a valid URL."))
            return

        if not os.path.exists(self.ytdlp_path):
            self.check_ytdlp_installation()
            return

        fmt = self.format_combo.currentData()
        quality_val = self.quality_combo.currentData()

        self.download_btn.setEnabled(False)
        self.progress_bar.setValue(0)
        self.append_log(_("🎵 Starting download in: %s\n") % self.download_dir)

        self.process = QProcess(self)
        self.process.readyReadStandardOutput.connect(self.handle_stdout)
        self.process.readyReadStandardError.connect(self.handle_stderr)
        self.process.finished.connect(self.process_finished)

        args = ["-P", self.download_dir]

        if fmt == "mp3":
            args.extend([
                "-x", "--audio-format", "mp3",
                "--audio-quality", quality_val,
                "--add-metadata",
                "--embed-thumbnail"
            ])
        else:
            args.extend([
                "-f", quality_val,
                "--add-metadata",
                "--embed-thumbnail"
            ])

        args.append(url)
        self.process.start(self.ytdlp_path, args)

    def parse_progress(self, text):
        match = re.search(r'\[download\]\s+(\d+\.\d+)%', text)
        if match:
            pct = int(float(match.group(1)))
            self.progress_bar.setValue(pct)

    def handle_stdout(self):
        data = self.process.readAllStandardOutput().data().decode("utf-8", errors="replace")
        self.parse_progress(data)
        self.append_log(data.strip())

    def handle_stderr(self):
        data = self.process.readAllStandardError().data().decode("utf-8", errors="replace")
        self.append_log(data.strip())

    def process_finished(self, exit_code, exit_status):
        self.download_btn.setEnabled(True)
        if exit_code == 0:
            self.progress_bar.setValue(100)
            self.append_log(_("\n🎉 Download completed successfully!"))
            QMessageBox.information(self, _("Completed"), _("The file has been saved to your selected directory."))
        else:
            self.append_log(_("\n❌ Process finished with errors (Exit code: %s).") % str(exit_code))
            QMessageBox.critical(self, _("Download Error"), _("There was a problem processing the video."))


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = KDownloader()
    window.show()
    sys.exit(app.exec())