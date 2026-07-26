#!/usr/bin/env python3
import os
import sys
import gettext
import urllib.request
import json
import subprocess
import re
from PyQt6.QtCore import QProcess, QSettings, QStandardPaths, Qt
from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
    QLineEdit, QPushButton, QTextEdit, QComboBox, QMessageBox, QFileDialog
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


class KDownloader(QWidget):
    def __init__(self):
        super().__init__()
        
        # Gestor de configuración persistente (~/.config/Simnandez/KDownloader.conf)
        self.settings = QSettings("Simnandez", "KDownloader")
        
        # 1. Obtener directorio de descarga por defecto (Música del sistema)
        default_music_dir = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.MusicLocation)
        if not default_music_dir:
            default_music_dir = os.path.expanduser("~/Music")
            
        self.download_dir = self.settings.value("download_dir", default_music_dir, type=str)
        if not os.path.exists(self.download_dir):
            os.makedirs(self.download_dir, exist_ok=True)

        self.ytdlp_path = "/usr/local/bin/yt-dlp"
        self.current_lang = self.settings.value("language", "es", type=str)
        
        global _
        _ = setup_i18n(self.current_lang)

        self.init_ui()
        self.check_clipboard_on_startup()
        self.check_ytdlp_installation()

    def init_ui(self):
        self.setWindowTitle(_("KDE YouTube Downloader"))
        self.resize(650, 520)
        layout = QVBoxLayout()

        # Selector de Idioma
        lang_layout = QHBoxLayout()
        lang_label = QLabel(_("Language:"))
        self.lang_combo = QComboBox()
        self.lang_combo.addItem("Español", "es")
        self.lang_combo.addItem("English", "en")
        
        idx = self.lang_combo.findData(self.current_lang)
        if idx >= 0:
            self.lang_combo.setCurrentIndex(idx)
        self.lang_combo.currentIndexChanged.connect(self.change_language)
        
        lang_layout.addWidget(lang_label)
        lang_layout.addWidget(self.lang_combo)
        lang_layout.addStretch()
        layout.addLayout(lang_layout)

        # Campo URL, Botón Pegar y Botón D-Bus Chrome
        url_layout = QHBoxLayout()
        url_label = QLabel(_("YouTube URL:"))
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText(_("Paste video link here..."))
        
        self.paste_btn = QPushButton(_("Paste"))
        self.paste_btn.clicked.connect(self.paste_from_clipboard)

        self.chrome_btn = QPushButton(_("From Chrome"))
        self.chrome_btn.setToolTip(_("Capture URL from active playback in Chrome via D-Bus"))
        self.chrome_btn.clicked.connect(self.capture_from_mpris)

        url_layout.addWidget(url_label)
        url_layout.addWidget(self.url_input)
        url_layout.addWidget(self.paste_btn)
        url_layout.addWidget(self.chrome_btn)
        layout.addLayout(url_layout)

        # Formato y Calidad
        options_layout = QHBoxLayout()
        format_label = QLabel(_("Format:"))
        self.format_combo = QComboBox()
        self.format_combo.addItem("MP3 (Audio)", "mp3")
        self.format_combo.addItem("MP4 (Video)", "mp4")
        self.format_combo.currentIndexChanged.connect(self.on_format_changed)
        
        quality_label = QLabel(_("Quality:"))
        self.quality_combo = QComboBox()

        options_layout.addWidget(format_label)
        options_layout.addWidget(self.format_combo)
        options_layout.addWidget(quality_label)
        options_layout.addWidget(self.quality_combo)
        options_layout.addStretch()
        layout.addLayout(options_layout)

        # Directorio de Descarga
        dir_layout = QHBoxLayout()
        dir_label = QLabel(_("Download directory:"))
        self.dir_input = QLineEdit(self.download_dir)
        self.dir_input.setReadOnly(True)
        self.browse_btn = QPushButton(_("Browse..."))
        self.browse_btn.clicked.connect(self.select_directory)
        
        dir_layout.addWidget(dir_label)
        dir_layout.addWidget(self.dir_input)
        dir_layout.addWidget(self.browse_btn)
        layout.addLayout(dir_layout)

        # Botón Descargar
        self.download_btn = QPushButton(_("Convert to MP3"))
        self.download_btn.clicked.connect(self.start_download)
        layout.addWidget(self.download_btn)

        # Registro de consola
        log_label = QLabel(_("Process progress:"))
        layout.addWidget(log_label)
        self.log_area = QTextEdit()
        self.log_area.setReadOnly(True)
        layout.addWidget(self.log_area)

        self.setLayout(layout)
        
        # Inicializar opciones de calidad según el formato por defecto (MP3)
        self.on_format_changed()

    def on_format_changed(self):
        self.quality_combo.clear()
        fmt = self.format_combo.currentData()
        
        if fmt == "mp3":
            self.quality_combo.addItem(_("320 kbps (Best)"), "0")
            self.quality_combo.addItem(_("192 kbps (Medium)"), "5")
            self.quality_combo.addItem(_("128 kbps (Low)"), "9")
            self.download_btn.setText(_("Convert to MP3"))
        else: # mp4
            self.quality_combo.addItem(_("Best Quality"), "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best")
            self.quality_combo.addItem(_("720p HD"), "bestvideo[height<=720][ext=mp4]+bestaudio[ext=m4a]/best[height<=720]")
            self.quality_combo.addItem(_("480p SD"), "bestvideo[height<=480][ext=mp4]+bestaudio[ext=m4a]/best[height<=480]")
            self.download_btn.setText(_("Download Video"))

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
        """Consulta el bus D-Bus de KDE/MPRIS para capturar la URL activa en Chrome"""
        try:
            # 1. Obtener lista de servicios MPRIS activos en D-Bus
            cmd_list = [
                "dbus-send", "--session", "--dest=org.freedesktop.DBus",
                "--type=method_call", "--print-reply",
                "/org/freedesktop/DBus", "org.freedesktop.DBus.ListNames"
            ]
            res = subprocess.run(cmd_list, capture_output=True, text=True)
            
            services = []
            for line in res.stdout.splitlines():
                if "org.mpris.MediaPlayer2." in line:
                    parts = line.split('"')
                    if len(parts) >= 2:
                        services.append(parts[1])

            found_url = None
            for service in services:
                # Filtrar o priorizar reproductores de navegador (chrome, chromium, etc.)
                cmd_meta = [
                    "dbus-send", "--session", "--print-reply",
                    f"--dest={service}", "/org/mpris/MediaPlayer2",
                    "org.freedesktop.DBus.Properties.Get",
                    "string:org.mpris.MediaPlayer2.Player", "string:Metadata"
                ]
                meta_res = subprocess.run(cmd_meta, capture_output=True, text=True)
                
                # Buscar patrones de URL de YouTube en los metadatos MPRIS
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
        else:  # mp4
            args.extend([
                "-f", quality_val,
                "--add-metadata",
                "--embed-thumbnail"
            ])

        args.append(url)
        self.process.start(self.ytdlp_path, args)

    def handle_stdout(self):
        data = self.process.readAllStandardOutput().data().decode("utf-8", errors="replace")
        self.append_log(data.strip())

    def handle_stderr(self):
        data = self.process.readAllStandardError().data().decode("utf-8", errors="replace")
        self.append_log(data.strip())

    def process_finished(self, exit_code, exit_status):
        self.download_btn.setEnabled(True)
        if exit_code == 0:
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