"""Read container timestamps in isolation from OpenCV's bundled FFmpeg."""

import argparse
from fractions import Fraction
from hashlib import file_digest
import json
from pathlib import Path
from struct import unpack
import sys
import tempfile


OPTIONS = {"protocol_whitelist": "none",
           "format_whitelist": "avi,mov,mp4,m4a,3gp,3g2,mj2,matroska,webm"}


def probe(path: Path, *, upright: bool = False) -> dict:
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
                    or (frame.width, frame.height) != (w, h) or frame.is_corrupt
                    or (upright and _display_matrix(frame) is not None)):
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


def plan_segments(ticks: list[int], unit: Fraction, end_tick: int) -> dict:
    """Partition an exact agenda without changing the original clock or exposure."""
    if not ticks or len(ticks) > 4352 or unit <= 0 or end_tick <= ticks[-1]:
        raise ValueError("Agenda fuera de perfil o sin límite exclusivo")
    ns = unit * 10**9
    if type(ns) is Fraction and type(end_tick) is int and all(type(t) is int for t in ticks):
        numerator, denominator = ns.numerator, ns.denominator
        even_denominator = 2 * denominator

        def rounded(tick):
            q, r = divmod(tick * numerator, denominator)
            # Exact ties-to-even, including negative ticks, without temporary Fractions.
            twice = 2 * r
            return q + (twice > denominator or (twice == denominator and q % 2 == 1))

        def aligned(tick):
            return tick * numerator % even_denominator == 0
    else:
        def rounded(tick):
            return round(tick * ns)

        def aligned(tick):
            return not (tick * ns) % 2

    times = [rounded(tick) for tick in ticks]
    duration = rounded(end_tick)
    if times[0] < 0 or not times[-1] < duration < 2**63 or any(
        b <= a for a, b in zip(times, times[1:])
    ):
        raise ValueError("PTS ambiguos o fuera de rango")
    # Later origins use even integer nanoseconds, which commute with ties-to-even.
    # Work backwards so a locally valid cut also has a feasible suffix.
    size = len(ticks)
    next_cut = {size: size}
    for first in range(min(size - 1, 4096), -1, -1):
        if first and not aligned(ticks[first]):
            continue
        limit = min(first + 256, size)
        if first == 0:
            limit = next((i for i in range(1, limit)
                          if rounded(ticks[i] - ticks[0]) != times[i] - times[0]), limit)
        for end in range(limit, first, -1):
            if end in next_cut:
                next_cut[first] = end
                break
    if 0 not in next_cut:
        raise ValueError("No hay partición exacta dentro del perfil")
    segments = []
    first = 0
    while first < size:
        end = next_cut[first]
        segments.append({
            "first": first, "count": end - first,
            "first_ns": str(times[first]), "last_ns": str(times[end - 1]),
        })
        first = end
    seams = [[a["last_ns"], b["first_ns"]] for a, b in zip(segments, segments[1:])]
    return {
        "segments": segments, "seams": seams,
        "prefix": ["0", str(times[0])], "tail": [str(times[-1]), str(duration)],
    }


def _display_matrix(frame):
    matrices = [bytes(value) for kind, value in frame.side_data.items() if kind.name == "DISPLAYMATRIX"]
    if not matrices and not frame.rotation:
        return None
    if len(matrices) != 1 or len(matrices[0]) != 36:
        raise ValueError("Matriz de presentación ausente o inválida")
    return unpack("=9i", matrices[0])


def inspect_plan(path: Path) -> dict:
    """Read the whole bounded source agenda without materializing pixels."""
    import av

    with path.open("rb") as stream, av.open(stream, options=OPTIONS) as media:
        if len(media.streams.video) != 1:
            raise ValueError("Pista ambigua")
        track = media.streams.video[0]
        unit = track.time_base
        w, h = track.cctx.width, track.cctx.height
        if not 16 <= min(w, h) or max(w, h) > 3840 or w*h > 3840*2160:
            raise ValueError("Fuera de perfil para derivación")
        ticks = []
        for frame in media.decode(video=0):
            if (len(ticks) >= 4352 or frame.is_corrupt or frame.pts is None
                    or frame.time_base != unit or (frame.width, frame.height) != (w, h)):
                raise ValueError("Cuadro fuera de perfil o sin PTS fiable")
            ticks.append(frame.pts)
            last = frame.duration
        if not ticks or not last or last < 0 or track.frames not in (0, len(ticks)):
            raise ValueError("Recuento o límite exclusivo de pista sin verificar")
        return plan_segments(ticks, unit, ticks[-1] + last)


def derive(path: Path, dest: Path, first: int, count: int) -> None:
    """Reduce a single bounded segment, keeping original order and tick deltas."""
    import av
    import numpy as np

    from sanvic.offline_video_orientation import orient_bgr, rotation_ccw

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
            unit = track.time_base
            times = []
            matrix = None
            angle = 0
            with av.open(str(out), "w", options={"video_track_timescale": str(unit.denominator)}) as output:
                video = output.add_stream("mpeg4")
                video.cctx.pix_fmt = "yuv420p"
                # MPEG-4 Part 2 cannot encode a 90000 denominator. Keep
                # the MP4 track at 90 kHz and require integral codec ticks.
                clock90 = unit == Fraction(1, 90000)
                video.cctx.time_base = Fraction(1, 30000) if clock90 else unit
                native_offsets = []
                video.cctx.max_b_frames = 0
                video.cctx.bit_rate = 6_000_000
                for i, frame in enumerate(media.decode(video=0)):
                    if (frame.is_corrupt or frame.pts is None or frame.time_base != unit
                            or (frame.width, frame.height) != (w, h)):
                        raise ValueError(f"Cuadro {i}: rotación o correspondencia no admitida")
                    if i < first:
                        continue
                    observed = _display_matrix(frame)
                    if not times:
                        origin = frame.pts
                        matrix = observed
                        angle = rotation_ccw(matrix, w, h) if matrix is not None else 0
                        width, height = (h, w) if angle in (-90, 90) else (w, h)
                        scale = min(1280/max(width, height), 720/min(width, height), 1)
                        video.cctx.width = int(width*scale)//2*2
                        video.cctx.height = int(height*scale)//2*2
                    if observed != matrix or (frame.rotation - angle) % 360:
                        raise ValueError(f"Cuadro {i}: orientación de presentación variable")
                    if clock90:
                        offset = frame.pts - origin
                        if offset % 3:
                            raise ValueError("PTS de 90 kHz no representable sin redondeo")
                        native_offsets.append(offset)
                    absolute = round(frame.pts*unit*10**9)
                    if (times and absolute <= times[-1]) or (
                        round((frame.pts-origin)*unit*10**9) != absolute-round(origin*unit*10**9)
                    ):
                        raise ValueError(f"Cuadro {i}: rebase PTS incompatible; consulta --plan")
                    times.append(absolute)
                    last = frame.duration
                    end = frame.pts
                    if matrix is None:
                        frame.pts -= origin
                    else:
                        # PyAV may return rows with padding; preserve pixel values
                        # while meeting the orientation helper's strict layout contract.
                        pixels = orient_bgr(np.ascontiguousarray(frame.to_ndarray(format="bgr24")), matrix)
                        frame = av.VideoFrame.from_ndarray(pixels, format="bgr24")
                        frame.pts, frame.time_base = end-origin, unit
                    output.mux(video.encode(frame))
                    if len(times) == count:
                        break
                if len(times) != count or not last or last < 0:
                    raise ValueError("Faltan cuadros o límite de la selección")
                output.mux(video.encode())
        result = probe(out, upright=True)
        if clock90 and (result["unit"] != str(unit) or result["ticks"] != native_offsets):
            raise ValueError("El derivado no conserva los ticks de 90 kHz")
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
        if matrix is not None:
            (stage/"orientation.json").write_text(json.dumps({
                "matrix": matrix, "source_width": w, "source_height": h,
                "rotation_ccw": angle, "output_width": result["width"],
                "output_height": result["height"],
            }))
        stage.rename(dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    operation = parser.add_mutually_exclusive_group()
    operation.add_argument("--derive", type=Path)
    operation.add_argument("--plan", action="store_true")
    operation.add_argument("--upright", action="store_true")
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
        elif args.plan:
            print(json.dumps(inspect_plan(args.source)))
        else:
            print(json.dumps(probe(args.source, upright=args.upright)))
    except ImportError:
        sys.exit("Falta PyAV: consultar docs/ACTION_ANNOTATION.md")
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
