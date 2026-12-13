"""Read container timestamps in isolation from OpenCV's bundled FFmpeg."""

import argparse
from hashlib import file_digest
import json
from pathlib import Path
import sys
import tempfile


OPTIONS = {"protocol_whitelist": "none",
           "format_whitelist": "avi,mov,mp4,m4a,3gp,3g2,mj2,matroska,webm"}


def probe(path: Path) -> dict:
    import av

    with path.open("rb") as stream, av.open(stream, options=OPTIONS) as media:
        if len(media.streams.video) != 1:
            raise ValueError("Se necesita una pista de vídeo inequívoca")
        track = media.streams.video[0]
        w, h = track.cctx.width, track.cctx.height
        if min(w, h) < 16 or max(w, h) > 1920 or w*h > 921600 or track.frames > 256:
            raise ValueError(f"{w}×{h}, recuento declarado {track.frames}: "
                             "máximo 921600 píxeles y 256 cuadros; preparar derivado")
        ticks = []
        unit = track.time_base
        for frame in media.decode(video=0):
            if (len(ticks) >= 256 or frame.pts is None or frame.time_base != unit
                    or (frame.width, frame.height) != (w, h) or frame.is_corrupt):
                raise ValueError(f"Cuadro {len(ticks)} fuera de perfil o sin PTS fiable")
            ticks.append(frame.pts)
            last = frame.duration
        if not ticks or not last or last < 0 or track.frames not in (0, len(ticks)):
            raise ValueError("Recuento o límite exclusivo de pista sin verificar")
        # Container end is only an upper bound. Never use it as review evidence.
        times = [round(t * unit * 10**9) for t in ticks + [ticks[-1] + last]]
        if times[0] < 0 or times[-1] >= 2**63 or any(a >= b for a, b in zip(times, times[1:])):
            raise ValueError("PTS ambiguos o fuera de rango")
        return dict(width=w, height=h, ticks=ticks, unit=str(unit),
                    pts=times[:-1], duration=times[-1])


def derive(path: Path, dest: Path, first: int, count: int) -> None:
    """Reduce a single bounded segment, keeping original order and tick deltas."""
    import av

    if not 0 <= first <= 4096 or not 1 <= count <= 256:
        raise ValueError("Inicio 0..4096, longitud 1..256")
    if (dest.exists() or dest.is_symlink() or dest.anchor.startswith("\\\\")
            or any((p / ".git").exists() for p in dest.resolve().parents)):
        raise ValueError("Elige una carpeta nueva local fuera de Git")
    before = path.stat()
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".incomplete-") as tmp:
        stage = Path(tmp)
        out = stage / "clip.mp4"
        with path.open("rb") as stream, av.open(stream, options=OPTIONS) as media:
            if len(media.streams.video) != 1:
                raise ValueError("Pista ambigua")
            track = media.streams.video[0]
            w, h = track.cctx.width, track.cctx.height
            if min(w, h) < 16 or w*h > 3840*2160:
                raise ValueError("Fuera de perfil para derivación")
            scale = min(1280/max(w, h), 720/min(w, h), 1)
            unit = track.time_base
            times = []
            with av.open(str(out), "w") as output:
                video = output.add_stream("mpeg4")
                video.cctx.width = int(w*scale)//2*2
                video.cctx.height = int(h*scale)//2*2
                video.cctx.pix_fmt = "yuv420p"
                video.cctx.time_base = unit
                video.cctx.max_b_frames = 0
                video.cctx.bit_rate = 6_000_000
                for i, frame in enumerate(media.decode(video=0)):
                    if (frame.is_corrupt or frame.pts is None or frame.time_base != unit
                            or frame.rotation or (frame.width, frame.height) != (w, h)):
                        raise ValueError(f"Cuadro {i}: rotación o correspondencia no admitida")
                    if i < first:
                        continue
                    if not times:
                        origin = frame.pts
                    times.append(round(frame.pts*unit*10**9))
                    last = frame.duration
                    end = frame.pts
                    frame.pts -= origin
                    output.mux(video.encode(frame))
                    if len(times) == count:
                        break
                if len(times) != count or not last or last < 0:
                    raise ValueError("Faltan cuadros o límite de la selección")
                output.mux(video.encode())
        result = probe(out)
        if times[0] < 0 or result["pts"] != [t-times[0] for t in times]:
            raise ValueError("El derivado no conserva los PTS")
        with path.open("rb") as src, out.open("rb") as dst:
            mapping = dict(original=file_digest(src, "sha256").hexdigest(),
                           sha256=file_digest(dst, "sha256").hexdigest(),
                           first=first, pts=list(map(str, times)),
                           duration=str(round((end+last)*unit*10**9)))
        after = path.stat()
        if (before.st_ino, before.st_size, before.st_mtime_ns) != (
                after.st_ino, after.st_size, after.st_mtime_ns):
            raise ValueError("Original modificado")
        (stage/"map.json").write_text(json.dumps(mapping))
        stage.rename(dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--derive", type=Path)
    parser.add_argument("--first", type=int, default=0)
    parser.add_argument("--count", type=int)
    args = parser.parse_args()
    if (args.source.anchor.startswith("\\\\") or args.source.is_symlink()
            or not args.source.is_file() or args.source.suffix.lower() not in
            {".avi", ".mov", ".mp4", ".mkv"}):
        parser.error("Se requiere vídeo regular local")
    try:
        if args.derive:
            if args.count is None:
                parser.error("Falta --count")
            derive(args.source, args.derive, args.first, args.count)
        else:
            print(json.dumps(probe(args.source)))
    except ImportError:
        sys.exit("Falta PyAV: consultar docs/ACTION_ANNOTATION.md")
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
