"""
main.py
ASTUN's entry point.
"""

import os
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"

# Add pip-installed NVIDIA CUDA library paths so CTranslate2 (used by faster-whisper) can find cuBLAS/cuDNN DLLs for GPU inference.
import sys
venv_site_packages = os.path.join(sys.prefix, "Lib", "site-packages")
_dll_handles = []
for _cuda_subpath in ["nvidia/cublas/bin", "nvidia/cudnn/bin"]:
    _full_path = os.path.join(venv_site_packages, *_cuda_subpath.split("/"))
    if os.name == "nt" and os.path.exists(_full_path):
        _dll_handles.append(os.add_dll_directory(_full_path))


# IMPORTANT: faster_whisper must be imported before PyQt5, or Whisper's
# model loading causes a native access violation (0xC0000005) due to
# a DLL conflict between PyQt5 and CTranslate2's OpenMP runtime.
import faster_whisper  # noqa: F401 (imported for side-effect/order only)

from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import QThread, Qt

from visual import AstunWindow
from assistant import AssistantWorker


def main():
    app = QApplication(sys.argv)

    window = AstunWindow()
    window.show()

    thread = QThread()
    worker = AssistantWorker()
    worker.moveToThread(thread)

    worker.state_changed.connect(window.set_state)
    worker.user_text_changed.connect(window.show_user_text)
    worker.pause_orb_requested.connect(window.pause_orb)
    worker.resume_orb_requested.connect(window.resume_orb)
    worker.astun_text_changed.connect(window.show_astun_text)
    worker.finished.connect(app.quit)

    window.window_closed.connect(worker.stop, Qt.DirectConnection)

    thread.started.connect(worker.run)
    worker.show_code_requested.connect(window.show_code)
    worker.hide_code_requested.connect(window.hide_code)
    thread.start()

    exit_code = app.exec_()

    worker.stop()
    thread.quit()
    # A live QThread must never be destroyed after a short timed wait.
    thread.wait()

    sys.exit(exit_code)


if __name__ == "__main__":
    main()