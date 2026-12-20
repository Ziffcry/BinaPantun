"""Private key for the Windows desktop edition of Bina Pantun."""
import ctypes as ct
from ctypes import wintypes as win
import os
from pathlib import Path

TARGET = "BinaPantun/Gemini/" + str(Path(__file__).resolve().parent)
GENERIC = 1
LOCAL_MACHINE = 2  # Persist for this user on this PC only.


class Credential(ct.Structure):
    _fields_ = [
        ("Flags", win.DWORD), ("Type", win.DWORD), ("TargetName", win.LPWSTR),
        ("Comment", win.LPWSTR), ("LastWritten", win.FILETIME),
        ("CredentialBlobSize", win.DWORD), ("CredentialBlob", ct.c_void_p),
        ("Persist", win.DWORD), ("AttributeCount", win.DWORD),
        ("Attributes", ct.c_void_p), ("TargetAlias", win.LPWSTR), ("UserName", win.LPWSTR),
    ]


def stored_key():
    if os.name != "nt":
        return ""
    api = ct.WinDLL("Advapi32", use_last_error=True)
    entry = ct.POINTER(Credential)()
    if not api.CredReadW(TARGET, GENERIC, 0, ct.byref(entry)):
        if ct.get_last_error() == 1168:  # ERROR_NOT_FOUND
            return ""
        raise RuntimeError("Tidak dapat membaca kunci Bina Pantun dalam Windows Credential Manager.")
    try:
        item = entry.contents
        return ct.string_at(item.CredentialBlob, item.CredentialBlobSize).decode("utf-16-le")
    finally:
        api.CredFree(entry)


def active_key():
    return stored_key() or os.getenv("BINA_PANTUN_GEMINI_API_KEY", "").strip()


def save_key(value):
    value = value.strip()
    if not (20 <= len(value) <= 1024 and value.isascii() and value.isprintable()
            and not any(ch in value for ch in " \"'=")):
        raise ValueError("Tampal kunci API sahaja, tanpa nama pemboleh ubah atau tanda petik.")
    raw = value.encode("utf-16-le")
    buffer = ct.create_string_buffer(raw)
    entry = Credential(Type=GENERIC, TargetName=TARGET, UserName="Gemini",
                       CredentialBlobSize=len(raw), CredentialBlob=ct.addressof(buffer),
                       Persist=LOCAL_MACHINE)
    api = ct.WinDLL("Advapi32", use_last_error=True)
    if not api.CredWriteW(ct.byref(entry), 0):
        raise RuntimeError("Windows tidak dapat menyimpan kunci. Cuba lagi.")


def setup():
    import tkinter as tk
    from tkinter import ttk, messagebox
    import webbrowser

    root = tk.Tk()
    root.title("Bina Pantun | Kunci API Gemini")
    root.resizable(False, False)
    frame = ttk.Frame(root, padding=24)
    frame.pack()
    ttk.Label(frame, text="Tukar kunci Gemini", font=("Segoe UI", 16, "bold")).pack(anchor="w")
    ttk.Label(frame, text="Kunci ini disimpan dalam Windows Credential Manager untuk folder ini sahaja.").pack(pady=(6, 16))
    ttk.Button(frame, text="1. Buka Google AI Studio",
               command=lambda: webbrowser.open("https://aistudio.google.com/apikey")).pack(anchor="w")
    ttk.Label(frame, text="2. Pilih Create API key dan salin kunci baharu.").pack(anchor="w", pady=(14, 6))
    ttk.Label(frame, text="3. Tampal kunci di sini").pack(anchor="w")
    field = ttk.Entry(frame, show="*", width=54)
    field.pack(fill="x", pady=(4, 16))
    field.focus_set()

    def save(event=None):
        try:
            save_key(field.get())
        except (ValueError, RuntimeError) as exc:
            messagebox.showerror("Bina Pantun", str(exc), parent=root)
            return
        field.delete(0, "end")
        messagebox.showinfo("Bina Pantun", "Kunci disimpan. Pilih Perhalus Pantun untuk mencubanya.", parent=root)
        root.destroy()

    ttk.Button(frame, text="Simpan kunci", command=save).pack(side="right")
    ttk.Button(frame, text="Batal", command=root.destroy).pack(side="left")
    root.bind("<Return>", save)
    root.bind("<Escape>", lambda event: root.destroy())
    root.mainloop()


if __name__ == "__main__":
    setup()
