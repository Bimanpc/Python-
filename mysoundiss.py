import tkinter as tk
from tkinter import ttk
from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
from pycaw.constants import CLSID_MMDeviceEnumerator


class MasterSoundControl(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("PC Master Sound Control")
        self.geometry("420x300")
        self.resizable(False, False)
        self.configure(bg="#1e1e2e")

        devices = AudioUtilities.GetSpeakers()
        interface = devices.Activate(
            IAudioEndpointVolume._iid_, "ctx", None
        )
        self.volume = interface.QueryInterface(IAudioEndpointVolume)

        self.muted = self.volume.GetMute()

        self._build_ui()

    # ---------- UI ----------
    def _build_ui(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("Vol.Horizontal.TScale",
                        background="#1e1e2e", troughcolor="#313244")

        title = tk.Label(self, text="🔊 Master Volume",
                         font=("Segoe UI", 16, "bold"),
                         fg="#cdd6f4", bg="#1e1e2e")
        title.pack(pady=(20, 5))

        self.percent_label = tk.Label(self, text="",
                                      font=("Segoe UI", 28, "bold"),
                                      fg="#89b4fa", bg="#1e1e2e")
        self.percent_label.pack(pady=5)

        self.slider = ttk.Scale(self, from_=0, to=100, orient="horizontal",
                                command=self.on_slide, style="Vol.Horizontal.TScale")
        self.slider.set(self.volume.GetMasterVolumeLevelScalar() * 100)
        self.slider.pack(fill="x", padx=30, pady=10)

        btn_frame = tk.Frame(self, bg="#1e1e2e")
        btn_frame.pack(pady=10)

        self.mute_btn = tk.Button(btn_frame, text=self._mute_text(),
                                  width=12, command=self.toggle_mute,
                                  bg="#f38ba8", fg="#1e1e2e",
                                  font=("Segoe UI", 10, "bold"),
                                  relief="flat", cursor="hand2")
        self.mute_btn.pack(side="left", padx=5)

        presets = [("25%", lambda: self.set_vol(25)),
                   ("50%", lambda: self.set_vol(50)),
                   ("75%", lambda: self.set_vol(75)),
                   ("Max", lambda: self.set_vol(100))]
        for text, cmd in presets:
            tk.Button(btn_frame, text=text, width=6, command=cmd,
                      bg="#a6e3a1", fg="#1e1e2e",
                      font=("Segoe UI", 9, "bold"),
                      relief="flat", cursor="hand2").pack(side="left", padx=2)

        self.update_display()

    # ---------- Logic ----------
    def on_slide(self, value):
        pct = int(float(value))
        self.volume.SetMasterVolumeLevelScalar(pct / 100, None)
        self.update_display(pct)

    def set_vol(self, pct):
        self.volume.SetMasterVolumeLevelScalar(pct / 100, None)
        self.slider.set(pct)
        self.update_display(pct)

    def toggle_mute(self):
        self.muted = not self.muted
        self.volume.SetMute(1 if self.muted else 0, None)
        self.mute_btn.config(text=self._mute_text())
        self.update_display()

    def _mute_text(self):
        return "Unmute 🔈" if self.muted else "Mute 🔇"

    def update_display(self, override=None):
        if self.muted:
            self.percent_label.config(text="MUTED", fg="#f38ba8")
            return
        pct = override if override is not None else \
            int(self.volume.GetMasterVolumeLevelScalar() * 100)
        self.percent_label.config(text=f"{pct}%", fg="#89b4fa")


if __name__ == "__main__":
    app = MasterSoundControl()
    app.mainloop()
