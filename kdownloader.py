import sys
import os
import subprocess
import urllib.request
import json
import gettext
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
                             QHBoxLayout, QLineEdit, QPushButton, QLabel,
                             QTextEdit, QMessageBox, QComboBox)
from PyQt6.QtCore import QProcess, QLocale

# Ruta base donde se buscarán los archivos .mo
LOCALE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'locale')
DOMAIN = 'kdownloader'

def get_translator(lang_code):
    """Carga el traductor para el dominio y carpeta especificados."""
    try:
        t = gettext.translation(DOMAIN, localedir=LOCALE_DIR, languages=[lang_code])
        return t.gettext
    except FileNotFoundError:
        # Fallback a devolver la misma cadena sin traducir
        return lambda s: s

class KdeDownloader(QMainWindow):
    def __init__(self):
        super().__init__()

        # Detectar idioma del sistema (ej: 'es' o 'en')
        sys_lang = QLocale.system().name()[:2]
        self.current_lang = sys_lang if sys_lang in ['es', 'en'] else 'en'
        self._ = get_translator(self.current_lang)

        self.resize(600, 420)
        self.ytdlp_path = "/usr/local/bin/yt-dlp".strip()

        # Detectar directorio de Música
        self.music_dir = os.path.expanduser('~/Música')
        if not os.path.exists(self.music_dir):
            self.music_dir = os.path.expanduser('~/Musica')
        if not os.path.exists(self.music_dir):
            os.makedirs(self.music_dir)

        self.init_ui()
        self.retranslate_ui()

        # Comprobar dependencia y versión tras cargar la interfaz
        self.check_and_install_ytdlp()

    def init_ui(self):
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        layout = QVBoxLayout(main_widget)

        # Fila superior: Selector de idioma
        lang_layout = QHBoxLayout()
        self.lang_lbl = QLabel()
        self.lang_combo = QComboBox()
        self.lang_combo.addItem("Español", "es")
        self.lang_combo.addItem("English", "en")

        index = self.lang_combo.findData(self.current_lang)
        if index != -1:
            self.lang_combo.setCurrentIndex(index)

        self.lang_combo.currentIndexChanged.connect(self.on_language_changed)
        lang_layout.addStretch()
        lang_layout.addWidget(self.lang_lbl)
        lang_layout.addWidget(self.lang_combo)
        layout.addLayout(lang_layout)

        # Fila de entrada de URL
        url_layout = QHBoxLayout()
        self.url_label = QLabel()
        self.url_input = QLineEdit()
        url_layout.addWidget(self.url_label)
        url_layout.addWidget(self.url_input)
        layout.addLayout(url_layout)

        # Botón de descarga
        self.download_btn = QPushButton()
        self.download_btn.clicked.connect(self.start_download)
        layout.addWidget(self.download_btn)

        # Consola de salida
        self.progress_lbl = QLabel()
        layout.addWidget(self.progress_lbl)
        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        layout.addWidget(self.log_output)

        # Proceso asíncrono
        self.process = QProcess(self)
        self.process.readyReadStandardOutput.connect(self.read_stdout)
        self.process.readyReadStandardError.connect(self.read_stderr)
        self.process.finished.connect(self.download_finished)

    def on_language_changed(self, index):
        self.current_lang = self.lang_combo.itemData(index)
        self._ = get_translator(self.current_lang)
        self.retranslate_ui()

    def retranslate_ui(self):
        """Actualiza la interfaz usando las funciones del traductor gettext cargado."""
        self.setWindowTitle(self._("KDE YouTube to MP3 Downloader"))
        self.lang_lbl.setText(self._("Language:"))
        self.url_label.setText(self._("YouTube URL:"))
        self.url_input.setPlaceholderText(self._("Paste video link here..."))
        self.download_btn.setText(self._("Convert to MP3"))
        self.progress_lbl.setText(self._("Process progress:"))

    def check_and_install_ytdlp(self):
        is_broken_link = os.path.islink(self.ytdlp_path) and not os.path.exists(self.ytdlp_path)

        if not os.path.exists(self.ytdlp_path) or is_broken_link:
            self.log_output.append(self._("⚠️ yt-dlp not detected in /usr/local/bin/. Preparing download..."))
            self.install_or_update_ytdlp()
        else:
            self.log_output.append(self._("💡 yt-dlp correctly detected in: %s") % self.ytdlp_path)
            self.check_for_updates()

    def check_for_updates(self):
        """Comprueba si la versión instalada coincide con la última publicada en GitHub."""
        try:
            # 1. Obtener versión local
            local_version = subprocess.check_output([self.ytdlp_path, "--version"], text=True).strip()
            self.log_output.append(self._("🔍 Installed version: %s") % local_version)

            # 2. Obtener última versión desde la API de GitHub
            req = urllib.request.Request(
                "https://api.github.com/repos/yt-dlp/yt-dlp/releases/latest",
                headers={'User-Agent': 'KdeDownloaderApp'}
            )
            with urllib.request.urlopen(req, timeout=5) as response:
                data = json.loads(response.read().decode('utf-8'))
                remote_version = data.get('tag_name', '').strip()

            # 3. Comparar y actualizar si difieren
            if remote_version and local_version != remote_version:
                self.log_output.append(
                    self._("🔄 New version available (%s). Updating from %s...") % (remote_version, local_version)
                )
                self.install_or_update_ytdlp()
            else:
                self.log_output.append(self._("✅ yt-dlp is up to date (%s).") % local_version)

        except Exception as e:
            # Si no hay conexión o falla la API, continuamos usando la versión local existente
            self.log_output.append(self._("⚠️ Could not check for updates: %s") % e)

    def install_or_update_ytdlp(self):
        """Descarga e instala la última versión disponible en /usr/local/bin/."""
        tmp_path = "/tmp/yt-dlp"
        url = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp"

        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)

            self.log_output.append(self._("⬇️ Downloading executable from GitHub..."))
            urllib.request.urlretrieve(url, tmp_path)
        except Exception as e:
            err_msg = self._("❌ Error during download: %s") % e
            self.log_output.append(err_msg)
            QMessageBox.critical(self, self._("Network Error"), self._("Could not download the file:\n%s") % e)
            self.download_btn.setEnabled(False)
            return

        self.log_output.append(self._("🔐 Requesting permissions to install in /usr/local/bin/..."))

        install_cmd = f'kdesu -c "mv -f {tmp_path} {self.ytdlp_path} && chmod a+rx {self.ytdlp_path}"'
        return_code = subprocess.call(install_cmd, shell=True)

        if return_code != 0:
            pkexec_cmd = f'pkexec sh -c "mv -f {tmp_path} {self.ytdlp_path} && chmod a+rx {self.ytdlp_path}"'
            return_code = subprocess.call(pkexec_cmd, shell=True)

        if return_code == 0 and os.path.exists(self.ytdlp_path):
            self.log_output.append(self._("✅ yt-dlp successfully installed in /usr/local/bin/yt-dlp."))
            QMessageBox.information(self, self._("Success"), self._("yt-dlp has been installed correctly."))
            self.download_btn.setEnabled(True)
        else:
            self.log_output.append(self._("❌ Error: Authentication cancelled or installation failed."))
            QMessageBox.critical(self, self._("Error"), self._("Could not move yt-dlp to /usr/local/bin/."))
            self.download_btn.setEnabled(False)

    def start_download(self):
        url = self.url_input.text().strip()
        if not url:
            QMessageBox.warning(self, self._("Empty Field"), self._("Please enter a valid URL."))
            return

        self.download_btn.setEnabled(False)
        self.log_output.clear()
        self.log_output.append(self._("🎵 Starting download in: %s\n") % self.music_dir)

        arguments = [
            "-x",
            "--audio-format", "mp3",
            "--extractor-args", "youtube:player_client=ios,android",
            "-P", self.music_dir,
            url
        ]

        self.process.start(self.ytdlp_path, arguments)

    def read_stdout(self):
        data = self.process.readAllStandardOutput().data().decode('utf-8', errors='ignore')
        self.log_output.insertPlainText(data)
        self.log_output.ensureCursorVisible()

    def read_stderr(self):
        data = self.process.readAllStandardError().data().decode('utf-8', errors='ignore')
        self.log_output.insertPlainText(data)
        self.log_output.ensureCursorVisible()

    def download_finished(self, exit_code):
        self.download_btn.setEnabled(True)
        if exit_code == 0:
            self.log_output.append(self._("\n🎉 Download completed successfully!"))
            self.url_input.clear()
            QMessageBox.information(self, self._("Completed"), self._("The MP3 file has been saved to your Music folder."))
        else:
            self.log_output.append(self._("\n❌ Process finished with errors (Exit code: %s).") % exit_code)
            QMessageBox.critical(self, self._("Download Error"), self._("There was a problem processing the video."))

if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Breeze")
    window = KdeDownloader()
    window.show()
    sys.exit(app.exec())
