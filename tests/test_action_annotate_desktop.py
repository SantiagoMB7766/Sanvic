"""Opt-in Tk rehearsal: python -m tests.test_action_annotate_desktop."""

from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

from tests.test_action_dino_generated import generate
from tools.action_annotation import export, load


def check_pending(editor, root: Path) -> None:
    # A missing cell in the blind clip must not expose training labels.
    editor.open(2)
    editor.listing.selection_set(0)
    editor.delete()
    editor.open(0)
    before = load(root/"annotation.json")
    editor.pending()
    assert editor.index == 2 and editor.i == editor.a == 0
    assert "lift" not in editor.options and before == load(root/"annotation.json")
    editor.seek(39)
    editor.finish()
    with patch("tkinter.messagebox.showinfo") as info:
        editor.pending()
        info.assert_called_once()
    editor.open(0)


def rehearse(root: Path) -> None:
    import tkinter as tk

    from tools.action_annotate import Editor

    generate(root)
    window = tk.Tk()
    editor = Editor(window, root, "producer")
    started = perf_counter()
    for i, split in enumerate(("train", "dev", "test"), 1):
        with (patch("tkinter.filedialog.askopenfilename", return_value=str(root/f"c{i}.avi")),
              patch("tkinter.messagebox.askyesno", side_effect=[True, False]),
              patch("tkinter.simpledialog.askstring", side_effect=[split, f"c{i} s{i} g{i}"])):
            editor.add()
        window.update()
        assert editor.i == 0
        if split == "test":
            assert "lift" not in editor.options
            for index, edge in ((12, "cut"), (24, "uncovered"), (32, "reset")):
                editor.seek(index)
                editor.boundary(edge)
            editor.seek(0)
            editor.start()
            editor.seek(39)
            editor.finish()
            editor.point()
        else:
            for start in range(0, 24*i, 24):
                for end, label in ((4, "idle"), (12, "lift"), (14, "reach"),
                                   (16, "slide"), (24, "place")):
                    editor.seek(start+end)
                    window.update()
                    if end == 4:
                        assert editor.photo.get(64, 64) == (255, 0, 0)
                    editor.kind.current(list(editor.options).index(label))
                    editor.finish()
            editor.seek(len(editor.images)-1)
            editor.kind.current(list(editor.options).index("idle"))
            editor.finish()
    window.destroy()
    window = tk.Tk()
    editor = Editor(window, root, "producer")
    check_pending(editor, root)
    editor.listing.selection_set(5)
    editor.edit()
    editor.seek(26)
    editor.kind.current(list(editor.options).index("ambiguous"))
    editor.finish()
    editor.seek(31)
    editor.kind.current(list(editor.options).index("idle"))
    editor.finish()
    window.update()
    assert editor.values[24] == "ambiguous"
    moved = (root/"c2.avi").rename(root/"held")
    try:
        export(root, editor.state, "v1")
    except ValueError as exc:
        assert "c2" in str(exc)
    else:
        raise AssertionError("Missing video accepted")
    moved.rename(root/"c2.avi")
    with (patch("tkinter.simpledialog.askstring", return_value="v1"),
          patch("shutil.disk_usage") as usage,
          patch("tkinter.messagebox.askyesno", return_value=False) as confirm):
        usage.return_value.free = 1
        editor.publish()
        assert "Puede faltar espacio" in confirm.call_args.args[1]
        assert not (root/"v1").exists()
    with (patch("tkinter.simpledialog.askstring", return_value="v1"),
          patch("tkinter.messagebox.askyesno", return_value=True),
          patch("tkinter.messagebox.showinfo")):
        editor.publish()
    clips = load(root/"v1/batch/clips.json")
    assert clips[0]["frames"][24]["status"] == "ambiguous"
    assert all("target" not in row for row in clips[2]["frames"])
    print(f"Tk: {sum(len(c['frames']) for c in clips)} frames, "
          f"{sum(len(c['marks']) for c in editor.state['clips'])} marks, "
          f"{perf_counter()-started:.3f} s automated")
    window.destroy()


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        rehearse(Path(folder)/"generated")
