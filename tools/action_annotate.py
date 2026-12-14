"""Editor privado para acciones observables. Solo fuentes locales autorizadas."""

import argparse
from bisect import bisect_left
from copy import deepcopy
from fractions import Fraction
import os
from pathlib import Path
import shutil
import subprocess
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from tools.action_annotation import (
    check_sources, edges, export, labels, load, save, scan, timeline, verify, video,
)


NAMES = {"lift": "Levantar", "place": "Depositar", "idle": "Fondo quieto",
         "reach": "Acercar / tocar", "slide": "Deslizar"}
OTHER = {"ambiguous": "Desconocido", "occlusion": "Oclusión",
         "absent": "Ausente", "error": "Error"}
EDGE = {"cut": "Corte", "reset": "Reset", "uncovered": "Sin cobertura"}


class Editor:
    def __init__(self, window: tk.Tk, root: Path, role: str):
        self.window, self.root = window, root
        self.path = root / "annotation.json"
        self.state = {"role": role, "clips": []}
        if self.path.is_symlink():
            raise ValueError("Expediente enlazado")
        if self.path.exists():
            self.state = load(self.path)
            if self.state["clips"]:
                check_sources(self.state)
            if self.state["role"] != role:
                raise ValueError("Usa otra carpeta para la custodia independiente")
        window.title("Sanvic · " + ("Santiago · referencias" if role == "review"
                                    else "Miguel · preparación"))
        window.report_callback_exception = self.error
        self.images = []
        top = ttk.Frame(window)
        top.pack(fill="x")
        ttk.Button(top, text="Añadir vídeo", command=self.add).pack(side="left")
        self.menu = ttk.Combobox(top, state="readonly", width=28)
        self.menu.pack(side="left")
        self.menu.bind("<<ComboboxSelected>>", lambda _: self.open(self.menu.current()))
        ttk.Button(top, text="Retirar clip", command=self.remove).pack(side="left")
        ttk.Button(top, text="Exportar versión", command=self.publish).pack(side="right")
        self.picture = ttk.Label(window, text="Añade un clip autorizado o elige uno de la lista.")
        self.picture.pack(pady=5)
        self.position = ttk.Label(window)
        self.position.pack()
        self.slider = tk.Scale(window, orient="horizontal", showvalue=False, length=680,
                               command=lambda i: self.seek(int(i)))
        self.slider.pack(fill="x")
        self.controls = ttk.Frame(window)
        nav = ttk.Frame(self.controls)
        nav.pack()
        for text, command in (("←", lambda: self.seek(self.i-1)),
                              ("→", lambda: self.seek(self.i+1)),
                              ("Ir a…", self.jump), ("Pendiente [P]", self.pending),
                              ("Inicio [I]", self.start)):
            ttk.Button(nav, text=text, command=command).pack(side="left")
        window.bind("<Left>", lambda _: self.images and self.seek(self.i-1))
        window.bind("<Right>", lambda _: self.images and self.seek(self.i+1))
        window.bind("<Home>", lambda _: self.images and self.seek(0))
        window.bind("<End>", lambda _: self.images and self.seek(len(self.images)-1))
        window.bind("i", lambda _: self.images and self.start())
        window.bind("p", lambda _: self.images and self.pending())
        self.selection = ttk.Label(self.controls)
        self.selection.pack()
        actions = ttk.Frame(self.controls)
        actions.pack()
        self.kind = ttk.Combobox(actions, state="readonly", width=20)
        self.kind.pack(side="left")
        for text, command in (("Fin excluido [O]", self.finish),
                              ("Solo punto final", self.point),
                              ("Retirar marca", self.delete)):
            ttk.Button(actions, text=text, command=command).pack(side="left")
        window.bind("o", lambda _: self.images and self.finish())
        line = ttk.Frame(self.controls)
        line.pack()
        for code, text in {**EDGE, "": "Quitar borde"}.items():
            ttk.Button(line, text=text, command=lambda c=code: self.boundary(c)).pack(side="left")
        self.listing = tk.Listbox(self.controls, height=5, width=88, exportselection=False)
        self.listing.pack(fill="x")
        self.listing.bind("<Double-1>", lambda _: self.edit())
        self.info = ttk.Label(self.controls)
        self.info.pack()
        self.refresh()
        if self.state["clips"]:
            try:
                self.open(0)
            except (ValueError, OSError) as exc:
                messagebox.showerror("Restaurar fuente o elegir otro clip", str(exc))

    def error(self, kind, exc, tb):
        if not isinstance(exc, (ValueError, OSError, subprocess.SubprocessError)):
            tk.Tk.report_callback_exception(self.window, kind, exc, tb)
        messagebox.showerror("Operación cancelada", str(exc))

    def refresh(self):
        self.menu["values"] = [f"{c['clip']} · {c['split']} · {c['video']}"
                               for c in self.state["clips"]]

    def commit(self, state):
        if state["clips"]:
            check_sources(state)
        if self.path.is_symlink() or (self.path.exists() and load(self.path) != self.state):
            raise ValueError("El expediente cambió fuera del editor. Reabre antes de continuar.")
        save(self.path, state)
        self.state = state
        self.refresh()

    def add(self):
        name = filedialog.askopenfilename(initialdir=self.root, title="Vídeo dentro del expediente")
        if not name:
            return
        path = Path(name)
        if path.parent != self.root:
            raise ValueError("Elige un archivo de la carpeta del expediente")
        review = self.state["role"] == "review"
        split = "test" if review else simpledialog.askstring("Partición", "train / dev / test")
        if not split or not messagebox.askyesno("Autorización", f"¿Fuente aprobada para {split}?"):
            return
        ids = simpledialog.askstring("Identidad", "ID clip, sesión y grupo separados por espacios"
                                     "\nMismo grupo para fuentes emparentadas. Ej.: c1 s1 g1")
        if not ids:
            return
        if len(ids.split()) != 3:
            raise ValueError("Falta clip, sesión o grupo")
        clip, session, group = ids.split()
        meta, images = scan(self.root, path.name)
        meta.update(clip=clip, session=session, group=group, split=split, marks=[], edges={})
        if messagebox.askyesno("Procedencia", "¿Derivado? Requiere mapa original 1:1 verificado."):
            mapping = filedialog.askopenfilename(initialdir=self.root, title="Mapa JSON verificado")
            if not mapping:
                return
            source = Path(mapping)
            if (source.parent != self.root or source.is_symlink() or source.suffix != ".json"
                    or not source.is_file() or source.stat().st_size > 64000):
                raise ValueError("Se necesita un mapa local del expediente")
            meta["map"] = load(source)
        state = deepcopy(self.state)
        state["clips"].append(meta)
        self.commit(state)
        self.open(len(state["clips"])-1, images)

    def remove(self):
        index = self.menu.current()
        if index >= 0 and messagebox.askyesno("Retirar", "¿Retirar clip y marcas del borrador?"):
            state = deepcopy(self.state)
            del state["clips"][index]
            self.commit(state)
            self.menu.set("")
            self.clear()

    def clear(self):
        self.images = []
        self.picture.configure(image="", text="Elige un clip")
        self.controls.pack_forget()
        self.position.configure(text="")

    def open(self, index, images=None):
        self.clear()
        self.menu.current(index)
        self.index = index
        clip = self.clip
        self.images = images or verify(self.root, clip)
        self.pts, self.first, _ = timeline(clip)
        self.blind = clip["split"] == "test" and self.state["role"] == "producer"
        self.options = ({"visible": "Visible (técnico)"} if self.blind else NAMES) | OTHER
        self.kind["values"] = list(self.options.values())
        self.kind.current(0)
        self.slider.configure(to=len(self.images)-1)
        self.controls.pack(fill="x")
        self.a = self.i = 0
        self.redraw()

    @property
    def clip(self):
        return self.state["clips"][self.index]

    def redraw(self):
        self.editing = None
        self.values = labels(self.clip, self.blind)
        self.borders = edges(self.clip)
        self.listing.delete(0, "end")
        for a, b, label in self.clip["marks"]:
            span = f"[{a+self.first}, {b+self.first})" if b < len(self.pts) else f"#{a+self.first}"
            self.listing.insert("end", f"{span}   {self.options[label]}")
        missing = self.values[:-1].count(None)
        ruptures = " ".join(f"{i+self.first}:{e}" for i, e in enumerate(self.borders)
                            if e in EDGE)
        self.info.configure(text=f"Guardado · {missing} celdas pendientes · "
                            "doble clic para editar · último punto sin marcar = desconocido\n"
                            f"{ruptures[:88]}")
        self.seek(self.i)

    def seek(self, index):
        if not self.images:
            return
        self.i = i = min(max(0, index), len(self.images)-1)
        self.slider.set(i)
        self.photo = tk.PhotoImage(data=self.images[i], format="ppm")
        self.picture.configure(image=self.photo)
        self.position.configure(text=f"#{self.first+i} · PTS {self.pts[i]} ns · "
                                f"{self.borders[i]} · {self.options.get(self.values[i], 'sin marca')}")
        action = "Sustituir" if self.editing is not None else "Marcar"
        self.selection.configure(text=f"{action} desde #{self.first+self.a} ({self.pts[self.a]} ns)"
                                 f" hasta antes de #{self.first+i} · {max(0, i-self.a)} cuadros")

    def jump(self):
        value = simpledialog.askstring("Saltar", "Segundos desde el inicio o #índice de origen")
        if value:
            if value.startswith("#"):
                i = int(value[1:])-self.first
            else:
                if not value.replace(".", "", 1).isdigit() or len(value) > 24:
                    raise ValueError("Usa segundos decimales no negativos")
                i = bisect_left(self.pts, self.pts[0]+Fraction(value)*10**9)
            if not 0 <= i < len(self.images):
                raise ValueError("Fuera del clip")
            self.seek(i)

    def pending(self):
        clips = self.state["clips"]
        for offset in range(len(clips)):
            index = (self.index + offset) % len(clips)
            clip = clips[index]
            blind = self.state["role"] == "producer" and clip["split"] == "test"
            cells = labels(clip, blind)[:-1]
            if None not in cells:
                continue
            if offset:
                self.open(index)
            self.editing = None
            self.a = cells.index(None)
            self.seek(self.a)
            return
        messagebox.showinfo("Pendiente", "No quedan celdas sin marcar. Revisa los bordes antes de exportar.")

    def start(self):
        self.a = self.i
        self.seek(self.i)

    def edit(self):
        if self.listing.curselection():
            self.editing = self.listing.curselection()[0]
            self.a, b, label = self.clip["marks"][self.editing]
            self.kind.current(list(self.options).index(label))
            self.seek(b)

    def change(self, operation):
        state = deepcopy(self.state)
        clip = state["clips"][self.index]
        operation(clip)
        labels(clip, self.blind)
        edges(clip)
        self.commit(state)
        self.a = self.i
        self.redraw()

    def finish(self, point=False):
        if not point and self.i <= self.a:
            raise ValueError("El fin excluido debe ser posterior al inicio")
        def update(clip):
            marks = clip["marks"]
            if self.editing is not None:
                del marks[self.editing]
            marks.append([self.i if point else self.a, self.i+int(point),
                          list(self.options)[self.kind.current()]])
            marks.sort()
        self.change(update)

    def point(self):
        if self.i != len(self.images)-1:
            raise ValueError("Solo para el último cuadro, sin extender exposición")
        self.finish(True)

    def delete(self):
        if self.listing.curselection():
            index = self.listing.curselection()[0]
            self.change(lambda c: c["marks"].pop(index))

    def boundary(self, code):
        def update(clip):
            if code:
                clip["edges"][str(self.i)] = code
            else:
                clip["edges"].pop(str(self.i), None)
        start = self.a
        self.change(update)
        self.a = start
        self.seek(self.i)

    def publish(self):
        if self.path.is_symlink() or not self.path.exists() or load(self.path) != self.state:
            raise ValueError("Falta el expediente guardado o cambió fuera del editor")
        version = simpledialog.askstring("Nueva versión", "Nombre corto, p. ej. v1")
        if not version:
            return
        budget = ""
        if self.state["role"] == "producer":
            # Upper bound before deduplication; filesystem usage can still change.
            payload = sum(video(self.root, c["video"]).stat().st_size
                          + 3*c["width"]*c["height"]*len(c["pts"]) for c in self.state["clips"])
            free = shutil.disk_usage(self.root).free
            mib = 1024**2
            budget = (f"Copias y BGR: hasta {(payload+mib-1)//mib} MiB + metadatos. "
                      f"Libres ahora: {free//mib} MiB.\n")
            if free <= payload:
                budget += "Puede faltar espacio. Cancela y libera espacio antes de reintentar.\n"
        if messagebox.askyesno("Continuidad revisada",
                budget + "¿Has comprobado en todos los clips el mapa, los parentescos, la cobertura "
                "entre cuadros y los cortes? Los bordes válidos sin ruptura se declararán cubiertos."):
            dest = export(self.root, self.state, version)
            messagebox.showinfo("Versión completa", str(dest / "complete.json"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--review", action="store_true", help="custodia independiente de test")
    args = parser.parse_args()
    os.umask(0o077)
    root = args.folder.expanduser()
    if root.is_symlink() or root.anchor.startswith("\\\\"):
        parser.error("Se requiere carpeta privada local")
    root.mkdir(mode=0o700, exist_ok=True)
    root = root.resolve()
    if any((p / ".git").exists() for p in (root, *root.parents)) or (
            os.name == "posix" and root.stat().st_mode & 0o077):
        parser.error("Usa carpeta privada fuera de Git (0700)")
    window = tk.Tk()
    Editor(window, root, "review" if args.review else "producer")
    window.mainloop()


if __name__ == "__main__":
    main()
